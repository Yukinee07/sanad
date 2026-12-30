"""Build data/build/library.db: the layer over all 715,790 reports.

Full-text index of every Arabic report, narrator cards, who taught whom, and
chains read from the text for reports whose chain the library did not record.
"""

from __future__ import annotations

import json
import os
import sqlite3
import time
from multiprocessing import Pool
from pathlib import Path

import numpy as np

from app.same import body, telling
from app.text import ar_index_text

ROOT = Path(__file__).resolve().parent.parent
RAW, BUILD = ROOT / "data" / "raw", ROOT / "data" / "build"
KG = RAW / "hadith-kg" / "hadith-kg.db"

# The library's scale of narrator reliability, in the words of the tradition.
RANKS = {
    0: ("Not assessed", "unknown"), 1: ("Companion of the Prophet", "companion"), 2: ("Highly reliable (thiqa thabt)", "reliable"),
    3: ("Reliable (thiqa)", "reliable"), 4: ("Truthful, good in hadith (saduq)", "truthful"), 5: ("Truthful but makes mistakes", "truthful"),
    6: ("Acceptable if supported (maqbul)", "acceptable"), 7: ("Condition unknown (majhul al-hal)", "unknown"), 8: ("Weak (da'if)", "weak"),
    9: ("Unknown (majhul)", "unknown"), 10: ("Abandoned (matruk)", "rejected"), 11: ("Accused of lying", "rejected"), 12: ("Fabricator", "rejected"),
}
GAPS = {30000: "inqita", 30001: "taliq", 30002: "irsal", 1131: "mubham", 9481: "unknown"}


def ro(path: Path) -> sqlite3.Connection:
    return sqlite3.connect(f"file:{path.as_posix()}?mode=ro", uri=True)


def index_slice(rng):
    """(search text, telling words) of a run of reports."""
    a, b = rng
    con = ro(KG)
    said: dict = {}
    for i, x, y in con.execute("SELECT hadith_id, start, end FROM hadith_rawis WHERE hadith_id BETWEEN ? AND ?", (a, b)):
        said.setdefault(i, []).append((x, y))
    out, tell = [], []
    for i, nass, s, e, g in con.execute("SELECT id, nass, matn_start, matn_end, group_id FROM hadiths WHERE id BETWEEN ? AND ?", (a, b)):
        text = nass[s:e] if s is not None and e and e - s > 15 else nass
        out.append((i, ar_index_text(text)))
        if g is not None:
            tell.append((i, g, " ".join(sorted(telling(body(nass, said.get(i, []), s))))))
    return out, tell


def edges(con):
    n = con.execute("SELECT count(*) FROM sanad_rawis").fetchone()[0]
    arr = np.fromiter((x for row in con.execute("SELECT sanad_id, rawi_id FROM sanad_rawis ORDER BY sanad_id, pos") for x in row), dtype=np.int64, count=n * 2).reshape(-1, 2)
    same = arr[1:, 0] == arr[:-1, 0]
    student, teacher, sid = arr[:-1, 1][same], arr[1:, 1][same], arr[:-1, 0][same]
    sh = np.zeros(int(arr[:, 0].max()) + 1, dtype=np.int64)
    for s, h in con.execute("SELECT id, hadith_id FROM sanads"):
        sh[s] = h
    ends = np.r_[~same, True]  # the last person of each chain is the one it goes back to
    tellers: dict[int, set[int]] = {}
    for h, r in zip(sh[arr[ends, 0]].tolist(), arr[ends, 1].tolist()):
        if r not in GAPS:
            tellers.setdefault(h, set()).add(r)
    key = np.unique(np.stack([teacher, student, sh[sid]], 1), axis=0)  # one per hadith
    pair, cnt = np.unique(key[:, :2], axis=0, return_counts=True)
    who = np.unique(np.stack([arr[:, 1], sh[arr[:, 0]]], 1), axis=0)
    rid, nh = np.unique(who[:, 0], return_counts=True)
    return pair, cnt, dict(zip(rid.tolist(), nh.tolist())), tellers


def main() -> None:
    t0 = time.time()
    final, path = BUILD / "library.db", BUILD / "library.new.db"  # swapped in only when complete
    path.unlink(missing_ok=True)
    db = sqlite3.connect(path)
    db.executescript(
        """PRAGMA journal_mode=OFF; PRAGMA synchronous=OFF;
        CREATE TABLE rawi(id INTEGER PRIMARY KEY, ar TEXT, full_ar TEXT, en TEXT, short TEXT, alt TEXT, rank_no INT, rank_ar TEXT, rank_en TEXT, band TEXT,
          tabaka INT, birth TEXT, death TEXT, death_year INT, lived TEXT, died_in TEXT, tadlis INT, ikhtilat INT, n_hadith INT, gap TEXT);
        CREATE TABLE edge(teacher INT, student INT, n INT, PRIMARY KEY(teacher, student)) WITHOUT ROWID;
        CREATE TABLE inferred(kg_id INTEGER PRIMARY KEY, path TEXT);
        CREATE TABLE telling(kg_id INTEGER PRIMARY KEY, group_id INT NOT NULL, words TEXT NOT NULL, tellers TEXT NOT NULL DEFAULT '');
        CREATE VIRTUAL TABLE lib_fts USING fts5(t, content='', columnsize=1, tokenize="unicode61 remove_diacritics 0");"""
    )
    con = ro(KG)
    pair, cnt, nh, tellers = edges(con)
    db.executemany("INSERT INTO edge VALUES(?,?,?)", ((int(a), int(b), int(n)) for (a, b), n in zip(pair, cnt)))
    db.execute("CREATE INDEX e_student ON edge(student)")
    names = {r[0]: r[1:] for r in ro(BUILD / "names.db").execute("SELECT id, en, short, alt FROM names")}
    for r in con.execute(
        "SELECT id, nickname, name, rank_no, rank, tabaka, birth_year_raw, death_year_raw, death_year, iqama, death_place, has_tadlis, has_ikhtilat FROM rawis"
    ).fetchall():
        en, short, alt = names.get(r[0], (None, None, None))
        label, band = RANKS.get(r[3], RANKS[0])
        gap = GAPS.get(r[0])
        if gap:
            label, band = "", "gap"
        db.execute("INSERT INTO rawi VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                   (r[0], r[1], r[2], en, short, alt, r[3], r[4], label, band, r[5], r[6], r[7], r[8], r[9], r[10], r[11], r[12], nh.get(r[0], 0), gap))
    print(f"narrators and {len(pair)} teacher-student links {time.time()-t0:.0f}s", flush=True)
    import duckdb

    q = f"SELECT hadith_id, path FROM '{(RAW / 'isnad-graph-lab' / 'chains.parquet').as_posix()}' WHERE provenance = 'inferred' AND len(path) > 1"
    read = duckdb.sql(q).fetchall()
    db.executemany("INSERT OR IGNORE INTO inferred VALUES(?,?)", ((h, json.dumps(p)) for h, p in read))
    for h, p in read:
        tellers.setdefault(h, {p[0]} - GAPS.keys())
    top = con.execute("SELECT max(id) FROM hadiths").fetchone()[0]
    step = 12000
    n = 0
    with Pool(10) as pool:
        for rows, tell in pool.imap_unordered(index_slice, [(a, a + step - 1) for a in range(0, top + 1, step)]):
            db.executemany("INSERT INTO lib_fts(rowid, t) VALUES(?,?)", rows)
            db.executemany("INSERT INTO telling VALUES(?,?,?,?)", ((i, g, w, " ".join(map(str, sorted(tellers.get(i, ()))))) for i, g, w in tell))
            n += len(rows)
    db.execute("CREATE INDEX t_group ON telling(group_id)")
    db.commit()
    db.execute("ANALYZE")
    db.commit()
    size, inferred = path.stat().st_size / 1e6, db.execute("SELECT count(*) FROM inferred").fetchone()[0]
    db.close()
    os.replace(path, final)
    print(f"indexed {n} reports, inferred chains {inferred}, {size:.0f} MB, {time.time()-t0:.0f}s")


if __name__ == "__main__":
    main()
