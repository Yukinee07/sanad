"""Build fatwa.db: every fatwa as its body published it, and every place in it that
quotes a hadith. Which narration a quotation is, is added later by pipeline/link.py.

Of a body that is only linked to (app/fatwas.py), neither the questions nor the answers
are written to the file: it can be put on a server without carrying them there."""

from __future__ import annotations

import json
import sqlite3
from collections import Counter
from concurrent.futures import ProcessPoolExecutor

from app.fatwas import BODIES, ONLY_LINKED, excerpt, opens
from app.text import en_index_text, ur_index_text
from pipeline.citations import citations
from pipeline.fatwas import Fatwa, load
from pipeline.link import BUILD, quoted_words

SCHEMA = """
CREATE TABLE body(id TEXT PRIMARY KEY, sort INT, n INT, n_ur INT, cites INT DEFAULT 0);
CREATE TABLE author(id INTEGER PRIMARY KEY, about TEXT UNIQUE);
CREATE TABLE fatwa(id INTEGER PRIMARY KEY, body TEXT NOT NULL, num TEXT NOT NULL, url TEXT NOT NULL, title TEXT NOT NULL, question TEXT, answer TEXT NOT NULL,
  mufti TEXT, date TEXT, topic TEXT, school TEXT, heads TEXT, author INT, opens INT, short INT, lang TEXT NOT NULL, UNIQUE(body, num));
CREATE TABLE quote(id INTEGER PRIMARY KEY, fatwa_id INT NOT NULL, start INT NOT NULL, end INT NOT NULL, books TEXT, quoted INT, intro TEXT, words TEXT NOT NULL, ar INT NOT NULL DEFAULT 0);
CREATE TABLE cites(fatwa_id INT NOT NULL, hadith_id INT NOT NULL, quote_id INT NOT NULL, named INT NOT NULL, how TEXT NOT NULL, sure REAL, PRIMARY KEY(fatwa_id, hadith_id, quote_id)) WITHOUT ROWID;
CREATE VIRTUAL TABLE words USING fts5(title, question, content='', tokenize='porter unicode61 remove_diacritics 2');
"""


def _work(f: Fatwa) -> tuple:
    if f.body in ONLY_LINKED:
        return 0, 0, []
    if f.lang != "en":  # what it quotes in Arabic is found by pipeline/arabic.py
        return (*excerpt(f.answer, f.opens, lang=f.lang), [])
    at = f.opens or 0
    at += opens(f.answer[at:], f.question, f.heads, f.mufti)
    return (*excerpt(f.answer, at), [(c.start, c.end, c.books, c.quoted, c.intro[-200:], quoted_words(c)) for c in citations(f.answer)])


def order(f: Fatwa) -> tuple:
    """The English ones first: only they are in the vectors of the English model."""
    return f.lang != "en", list(BODIES).index(f.body), (0, int(f.num), "") if f.num.isdigit() else (1, 0, f.num)


def main() -> None:
    fs = sorted(load(), key=order)
    with ProcessPoolExecutor(6) as pool:
        found = list(pool.map(_work, fs, chunksize=400))
    path = BUILD / "fatwa.db"
    path.unlink(missing_ok=True)
    con = sqlite3.connect(path)
    con.executescript(SCHEMA)
    authors: dict[str, int] = {}
    q = 0
    for i, (f, (at, end, quotes)) in enumerate(zip(fs, found), 1):
        who = authors.setdefault(f.about, len(authors) + 1) if f.about else None
        question, answer = ("", "") if f.body in ONLY_LINKED else (f.question, f.answer)
        con.execute("INSERT INTO fatwa VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)", (
            i, f.body, f.num, f.url, f.title, question, answer, f.mufti or None, f.date or None, f.topic or None, f.school or None, json.dumps(f.heads, ensure_ascii=False) if f.heads else None, who, at, end, f.lang))
        con.execute("INSERT INTO words(rowid, title, question) VALUES(?,?,?)", (i, en_index_text(f.title), en_index_text(question)) if f.lang == "en" else (i, ur_index_text(f.title), ""))
        for start, stop, books, quoted, intro, words in quotes:
            q += 1
            con.execute("INSERT INTO quote VALUES(?,?,?,?,?,?,?,?,0)", (q, i, start, stop, json.dumps(books), quoted, intro, words))
    con.executemany("INSERT INTO author VALUES(?,?)", [(n, a) for a, n in authors.items()])
    n, ur = Counter(f.body for f in fs), Counter(f.body for f in fs if f.lang == "ur")
    con.executemany("INSERT INTO body(id, sort, n, n_ur) VALUES(?,?,?,?)", [(b, k, n[b], ur[b]) for k, b in enumerate(BODIES)])
    con.executescript("CREATE INDEX q_fatwa ON quote(fatwa_id); CREATE INDEX c_hadith ON cites(hadith_id);")
    con.commit()
    con.execute("VACUUM")
    con.close()
    print(f"fatwa.db: {len(fs)} fatwas {dict(n)}, {q} places that quote a hadith")


if __name__ == "__main__":
    main()
