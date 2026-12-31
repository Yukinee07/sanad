"""Build data/build/urdu.db: the Urdu translations of seven collections, each tied to its
narration, and a word index of them.

The translations were made by people and come from the same open dataset as an Arabic text
with the same numbers. So the Arabic is lined up with ours, as for every other source, and
the number then only leads from that Arabic to its translation. An Urdu question can be
compared with Urdu, and a reader can read the hadith in it. Nothing here is translated by
a machine.
"""

from __future__ import annotations

import json
import re
import sqlite3
import sys
import time

import numpy as np

from app.text import ur_index_text
from pipeline.align import align
from pipeline.build_core import BUILD, RAW, good

BOOKS = ("bukhari", "muslim", "abudawud", "tirmidhi", "nasai", "ibnmajah", "malik")
_TOLD = re.compile(r"بیان کیا|بیان کی|خبر دی|حدیث|روایت|سنا|ان سے|انہوں نے|انھوں نے|ہم سے|مجھ سے|ہمیں|مجھے|نے کہا|کہا")
_MATTER = re.compile(r"نبی|رسول|پیغمبر|[آا]پ ?(?:صلی|ﷺ|نے)|«|\"|“|:")


def clean(s: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", s or "")).strip()


def matter(s: str) -> str:
    """The translation without the names it begins with, for searching only."""
    parts = re.split(r"(?<=[،,۔])\s*", s)
    k = 0
    while k < len(parts) - 1 and _TOLD.search(parts[k]) and not _MATTER.search(parts[k]) and len(parts[k].split()) <= 22:
        k += 1
    rest = " ".join(parts[k:])
    return rest if len(rest.split()) >= 5 else s


def main() -> None:
    t0 = time.time()
    core = sqlite3.connect(f"file:{(BUILD / 'core.db').as_posix()}?mode=ro", uri=True)
    path = BUILD / "urdu.new.db"
    path.unlink(missing_ok=True)
    db = sqlite3.connect(path)
    db.executescript("""CREATE TABLE urdu(hadith_id INTEGER PRIMARY KEY, text TEXT NOT NULL, search TEXT NOT NULL);
        CREATE VIRTUAL TABLE ur_fts USING fts5(body, content='', tokenize='unicode61 remove_diacritics 0');""")
    for b in BOOKS:
        read = lambda lang: json.loads((RAW / "hadith-api" / "editions" / f"{lang}-{b}.json").read_text(encoding="utf-8"))["hadiths"]  # noqa: B023
        said = {str(h["hadithnumber"]): t for h in read("urd") if len((t := clean(h["text"])).split()) > 2}
        ara = [h for h in read("ara") if h["text"].strip()]
        ours = core.execute("SELECT id, text_ar FROM hadith WHERE coll=? ORDER BY id", (b,)).fetchall()
        n = 0
        for (i, _), m in zip(ours, align([r[1] for r in ours], [h["text"] for h in ara])):
            if good(m) and m["score"] > 0.8 and (t := said.get(str(ara[m["j"]]["hadithnumber"]))):
                db.execute("INSERT INTO urdu VALUES(?,?,?)", (i, t, s := matter(t)))
                db.execute("INSERT INTO ur_fts(rowid, body) VALUES(?,?)", (i, ur_index_text(s)))
                n += 1
        print(f"{b}: {len(said)} in Urdu, {n} of our {len(ours)} entries have one ({time.time() - t0:.0f} s)", flush=True)
    db.commit()
    db.close()
    path.replace(BUILD / "urdu.db")


def check() -> None:
    """Take out every Urdu text that does not say what the English of its entry says.

    The Arabic settled the match; this is a second look at it, by meaning, once the vectors are there.
    A text goes if it is far from its English, or clearly closer to that of an entry next to it. Of
    27 texts read by hand just inside these two lines, all belonged to their entry."""
    def spans(ids: np.ndarray) -> dict[int, slice]:
        at = np.flatnonzero(np.r_[True, ids[1:] != ids[:-1]])
        return {int(ids[a]): slice(a, b) for a, b in zip(at, np.r_[at[1:], len(ids)])}

    ur, en = (np.load(BUILD / f).astype(np.float32) for f in ("vec_urdu.npy", "vec_english_m.npy"))
    ids = np.load(BUILD / "vec_urdu_ids.npy")
    mine, theirs = spans(ids), spans(np.load(BUILD / "vec_english_ids.npy"))
    both = [i for i in sorted(mine) if i in theirs]
    close = lambda a, b: float((ur[mine[a]] @ en[theirs[b]].T).max())  # noqa: E731
    wrong = []
    for k, i in enumerate(both):
        own = close(i, i)
        if own < 0.45 or max((close(i, both[j]) for j in (k - 2, k - 1, k + 1, k + 2) if 0 <= j < len(both)), default=0) - own > 0.1:
            wrong.append(i)
    keep = ~np.isin(ids, wrong)
    keys = np.load(BUILD / "vec_urdu_keys.npy")
    with sqlite3.connect(BUILD / "urdu.db") as db:
        for i in wrong:
            text = db.execute("SELECT search FROM urdu WHERE hadith_id=?", (i,)).fetchone()[0]
            db.execute("INSERT INTO ur_fts(ur_fts, rowid, body) VALUES('delete', ?, ?)", (i, ur_index_text(text)))
            db.execute("DELETE FROM urdu WHERE hadith_id=?", (i,))
    for name, part in (("", np.load(BUILD / "vec_urdu.npy")), ("_ids", ids), ("_keys", keys)):
        np.save(BUILD / f"vec_urdu{name}.npy", part[keep])
    print(f"{len(wrong)} Urdu texts did not fit their entry and were taken out, {len(both) - len(wrong)} stay")


if __name__ == "__main__":
    check() if sys.argv[1:] == ["check"] else main()
