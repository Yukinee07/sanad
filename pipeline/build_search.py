"""Build data/build/search.db: word indexes for the collections, and the
explanations of HadeethEnc.com tied to the narrations they explain."""

from __future__ import annotations

import json
import math
import os
import re
import sqlite3
import time
from collections import Counter, defaultdict
from pathlib import Path

from app.text import ar_compare_tokens, ar_index_text, ar_norm, ar_stem, en_index_text
from pipeline.align import most

ROOT = Path(__file__).resolve().parent.parent
RAW, BUILD = ROOT / "data" / "raw", ROOT / "data" / "build"

NAMED = [("bukhari", "البخاري"), ("muslim", "مسلم"), ("abudawud", "ابو داود"), ("tirmidhi", "الترمذي"), ("nasai", "النسا"), ("ibnmajah", "ابن ماجه"), ("ahmad", "احمد"), ("malik", "مالك"), ("darimi", "الدارمي")]


def tri(toks):
    return frozenset(tuple(toks[i : i + 3]) for i in range(len(toks) - 2))


def main() -> None:
    t0 = time.time()
    core = sqlite3.connect(f"file:{(BUILD / 'core.db').as_posix()}?mode=ro", uri=True)
    core.row_factory = sqlite3.Row
    path = BUILD / "search.new.db"
    path.unlink(missing_ok=True)
    db = sqlite3.connect(path)
    db.executescript(
        """PRAGMA journal_mode=OFF; PRAGMA synchronous=OFF;
        CREATE VIRTUAL TABLE en_fts USING fts5(head, body, content='', tokenize="porter unicode61 remove_diacritics 2");
        CREATE VIRTUAL TABLE ar_fts USING fts5(head, body, content='', tokenize="unicode61 remove_diacritics 0");
        CREATE TABLE vocab(word TEXT PRIMARY KEY) WITHOUT ROWID;
        CREATE TABLE explain(id INTEGER PRIMARY KEY, title_en TEXT, text_en TEXT, explanation_en TEXT, grade_en TEXT, attribution_en TEXT,
          title_ar TEXT, text_ar TEXT, explanation_ar TEXT, benefits_ar TEXT, words_ar TEXT, grade_ar TEXT, attribution_ar TEXT, reference_ar TEXT);
        CREATE TABLE explain_link(hadith_id INT, explain_id INT, score REAL, PRIMARY KEY(hadith_id, explain_id)) WITHOUT ROWID;"""
    )
    rows = core.execute(
        "SELECT h.id, h.coll, h.narrator, h.text_en, h.text_ar, h.chapter_en, h.chapter_ar, h.source_id, h.group_id, b.name_en, b.name_ar "
        "FROM hadith h LEFT JOIN books b ON b.coll=h.coll AND b.book_no=h.book_no"
    ).fetchall()
    pool, inv, by_group = {}, defaultdict(list), defaultdict(list)
    uses: Counter = Counter()  # in how many narrations each word occurs
    seen: Counter = Counter()
    for r in rows:
        if r["source_id"] is None:  # an anthology entry with a known source is found through that source
            if r["text_en"]:
                db.execute("INSERT INTO en_fts(rowid, head, body) VALUES(?,?,?)", (r["id"], en_index_text(f"{r['name_en'] or ''} {r['chapter_en'] or ''}"), en_index_text(f"{r['narrator'] or ''} {r['text_en']}")))
                seen.update(set(en_index_text(f"{r['name_en'] or ''} {r['chapter_en'] or ''} {r['text_en']}").split()))
            db.execute("INSERT INTO ar_fts(rowid, head, body) VALUES(?,?,?)", (r["id"], ar_index_text(f"{r['name_ar'] or ''} {r['chapter_ar'] or ''}"), ar_index_text(r["text_ar"])))
        if r["coll"] in ("riyadussalihin", "bulugh", "mishkat", "nawawi40", "qudsi40", "shahwaliullah40"):
            continue
        toks = ar_compare_tokens(r["text_ar"])
        s = tri(toks)
        stems = frozenset(map(ar_stem, toks))
        pool[r["id"]] = (r["coll"], s, r["group_id"], stems)
        uses.update(stems)
        by_group[r["group_id"]].append(r["id"])
        for g in s:
            inv[g].append(r["id"])
    db.executemany("INSERT INTO vocab VALUES(?)", ((w,) for w, n in seen.items() if n >= 4 and not w.isdigit()))
    print(f"word indexes {time.time()-t0:.0f}s", flush=True)

    import duckdb

    en = {r[0]: r[1:] for r in duckdb.sql(
        f"SELECT hadeethenc_id, title, text, explanation, grade, attribution_text FROM '{(RAW / 'hadeethenc' / 'hadeethenc-en.parquet').as_posix()}'").fetchall()}
    n_link = n_item = 0
    with open(RAW / "hadeethenc" / "all_hadiths.jsonl", encoding="utf-8") as f:
        for line in f:
            h = json.loads(line)
            i = int(h["id"])
            e = en.get(i, (None,) * 5)
            main_text = re.split(r"\s(?:وفي|و في|ولمسلم|وللبخاري|وعند) ?(?:رواية|لفظ|البخاري|مسلم)?\s*[:»«]", h["hadeeth"] or "")[0]
            toks = ar_compare_tokens(main_text if len(main_text) > 60 else h["hadeeth"] or "")
            start = next((k for k, w in enumerate(toks[:16]) if w in ("قال", "يقول", "قالت", "ان", "انه")), 0)
            s = tri(toks[start:])
            if len(s) < 5:
                continue
            att = ar_norm(h["attribution"] or "")
            named = {k for k, w in NAMED if w in att} | ({"bukhari", "muslim"} if "متفق عليه" in att else set())
            hits: Counter = Counter()
            for g in s:
                js = inv.get(g)
                if js and len(js) < 600:
                    hits.update(js)
            told = set(map(ar_stem, toks[start:]))
            weight = {w: math.log(len(pool) / uses[w]) if uses[w] else math.log(len(pool)) for w in told}
            total = sum(weight.values())
            # "If Allah wills good for someone, He ..." opens more than one narration: what
            # follows must be there too, so the rare words count as well as the run of words.
            tells = lambda j: sum(weight[w] for w in told & pool[j][3]) >= 0.68 * total  # noqa: E731
            good = [(len(s & pool[j][1]) / len(s), j) for j, _ in most(hits, 80) if tells(j)]
            good = [(c, j) for c, j in good if c >= 0.75 and (not named or pool[j][0] in named)] or [(c, j) for c, j in good if c >= 0.88]
            if not good:
                continue
            groups = {pool[j][2] for _, j in good if pool[j][2] is not None}
            linked = dict((j, c) for c, j in good)
            for g in groups:  # the same narration in the other collections
                for j in by_group[g]:
                    c = len(s & pool[j][1]) / len(s)
                    if c >= 0.75 and tells(j):
                        linked[j] = max(c, linked.get(j, 0))
            hints = h.get("hints") or []
            words = h.get("word_meaning")
            db.execute("INSERT OR REPLACE INTO explain VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)", (
                i, *e, h["title"], h["hadeeth"], h["explanation"], json.dumps(hints, ensure_ascii=False) if hints else None,
                json.dumps(words, ensure_ascii=False) if words else None, h["grade"], h["attribution"], h["reference"]))
            db.executemany("INSERT OR IGNORE INTO explain_link VALUES(?,?,?)", ((j, i, round(c, 3)) for j, c in linked.items()))
            n_link, n_item = n_link + len(linked), n_item + 1
    db.execute("CREATE INDEX x_explain ON explain_link(explain_id)")
    db.commit()
    covered = db.execute("SELECT count(DISTINCT hadith_id) FROM explain_link").fetchone()[0]
    db.close()
    os.replace(path, path := BUILD / "search.db")
    print(f"explanations placed {n_item} of 3574, on {covered} narrations; {path.stat().st_size/1e6:.0f} MB, {time.time()-t0:.0f}s")


if __name__ == "__main__":
    main()
