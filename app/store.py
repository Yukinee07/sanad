"""Read-only access to the built databases."""

from __future__ import annotations

import json
import re
import sqlite3
import threading
from functools import lru_cache
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BUILD = ROOT / "data" / "build"
KG = ROOT / "data" / "raw" / "hadith-kg" / "hadith-kg.db"

TIERS = {
    1: ("sahih", "Sahih", "Authentic: an unbroken chain of trustworthy narrators"),
    2: ("hasan", "Hasan", "Good: accepted as evidence, a step below Sahih"),
    3: ("differ", "Scholars differ", "Accepted by some but not by others, or accepted only in part"),
    4: ("daif", "Da'if", "Weak: its attribution is not established"),
    5: ("rejected", "Very weak or fabricated", "Too weak to rely on, or invented"),
    6: ("ungraded", "Not graded here", "Our sources hold no scholar's grading, so its standing is open"),
}
# The order on the page. What nobody has graded is not a verdict, least of all the worst
# one, so it stands after what is accepted and disputed and before what is rejected.
SHELVES = (1, 2, 3, 6, 4, 5)
TYPES = {
    0: ("qudsi", "Hadith Qudsi", "The Prophet relates words from Allah"),
    1: ("marfu", "Prophetic hadith", "Attributed to the Prophet"),
    2: ("mawquf", "Companion's report", "Words or actions of a Companion, not attributed to the Prophet"),
    3: ("maqtu", "Successor's report", "Words or actions of a later generation, not attributed to the Prophet"),
}
_local = threading.local()


def db() -> sqlite3.Connection:
    """One connection per thread with every database attached under a short name."""
    con = getattr(_local, "con", None)
    if con is None:
        con = sqlite3.connect(f"file:{(BUILD / 'core.db').as_posix()}?mode=ro", uri=True, check_same_thread=False)
        con.row_factory = sqlite3.Row
        for name, path in (("lib", BUILD / "library.db"), ("sx", BUILD / "search.db"), ("kg", KG), ("fx", BUILD / "fatwa.db"), ("ux", BUILD / "urdu.db")):
            if name not in ("fx", "ux") or path.exists():  # the site also runs without the fatwas and the Urdu
                con.execute(f"ATTACH 'file:{path.as_posix()}?mode=ro' AS {name}")
        con.execute("PRAGMA cache_size=-16000")
        _local.con = con
    return con


@lru_cache(maxsize=1)
def collections() -> dict[str, dict]:
    return {r["id"]: dict(r) for r in db().execute("SELECT * FROM collections ORDER BY sort")}


@lru_cache(maxsize=1)
def book_names() -> dict[tuple[str, int], tuple[str, str]]:
    return {(r["coll"], r["book_no"]): (clean_heading(r["name_en"]), r["name_ar"]) for r in db().execute("SELECT * FROM books")}


@lru_cache(maxsize=1)
def library_books() -> dict[int, dict]:
    return {r["id"]: dict(r) for r in db().execute("SELECT id, name, author_name, author_death_year, tasnif FROM kg.books")}


def clean_heading(s: str | None) -> str:
    return re.sub(r"\s*\(Kitab[^)]*\)", "", s or "").strip()


@lru_cache(maxsize=60000)
def rawi(i: int) -> dict:
    if i == -1:
        return {"id": -1, "name": "Prophet Muhammad \ufdfa", "ar": "النبي محمد \ufdfa", "band": "prophet", "rank": "", "gap": None}
    r = db().execute("SELECT * FROM lib.rawi WHERE id=?", (i,)).fetchone()
    if r is None:
        return {"id": i, "name": None, "ar": "راو غير معروف", "band": "unknown", "rank": "Not in the narrator index", "gap": None}
    return {
        "id": i, "name": r["short"] or r["en"], "full": r["en"], "ar": r["ar"], "band": r["band"], "rank": r["rank_en"], "rank_ar": r["rank_ar"],
        "death": r["death"], "gen": r["tabaka"], "tadlis": bool(r["tadlis"]), "gap": r["gap"], "n": r["n_hadith"],
    }


def companions_of(hid: int) -> list[dict]:
    """The people the narration is told from: the top of each recorded chain, in the
    order in which the text names them."""
    heads = [chain(r[0])[0] for r in db().execute("SELECT sanad_id FROM chains WHERE hadith_id=? ORDER BY place, sanad_id", (hid,)) if chain(r[0])]
    top = [p for p in map(rawi, dict.fromkeys(heads)) if not p["gap"]]
    if not top and (path := path_from_text(hid)):
        top = [p for p in [rawi(path[0])] if not p["gap"]]
    return top


# Places where the library takes a narrator for his namesake. al-Bukhari 5590 says
# "Ibn Yazid ibn Jabir", who is reliable, not al-Sulami; in 97 Ibn Hajar shows that
# Salih ibn Hayyan is Salih ibn Salih ibn Hayy. al-Nasa'i 5485 and al-Adab 1175 say
# "Abu Sa'id al-Khudri", al-Nasa'i 3560 "from Ibn 'Abbas, from 'Umar", Abu Dawud 1329
# "from Abu Qatada". (library record, wrong) -> right
NAMESAKES = {(5187, 4514): 4515, (96, 3865): 3879, (26332, 3232): 3260, (677844, 3232): 3260, (24436, 4967): 5913, (17456, 6458): 1190}
# In al-Tirmidhi 2369 it is Abu 'Awana's version that leaves out Abu Hurayra, not
# Shayban's; in Abu Dawud 1329 nobody is missing above Abu Qatada; Muslim 2267a says
# "Abu Salama said: Abu Qatada said", not Abu Hurayra. chain -> its last person
ENDS_WITH = {25412: 4396, 25413: 30002, 29171: None, 29172: None, 19220: 1190, 19221: 1190}


@lru_cache(maxsize=50_000)
def chain(sanad_id: int) -> tuple[int, ...]:
    """The people of a recorded chain, from its source down to the compiler."""
    q = "SELECT s.hadith_id, x.rawi_id FROM kg.sanad_rawis x JOIN kg.sanads s ON s.id=x.sanad_id WHERE x.sanad_id=? ORDER BY x.pos DESC"
    ids = [NAMESAKES.get((h, i), i) for h, i in db().execute(q, (sanad_id,))]
    if sanad_id in ENDS_WITH:
        ids = [i for i in [ENDS_WITH[sanad_id], *ids[1:]] if i is not None]
    return tuple(ids)


def inferred_path(kg_id: int) -> list[int] | None:
    """For a library record: the chain read from the names in its own text."""
    r = db().execute("SELECT path FROM lib.inferred WHERE kg_id=?", (kg_id,)).fetchone()
    return json.loads(r[0]) if r else None


def path_from_text(hid: int) -> list[int] | None:
    """For an entry of the collections: the same, once everyone in it was found in the entry."""
    r = db().execute("SELECT path FROM inferred WHERE hadith_id=?", (hid,)).fetchone()
    return json.loads(r[0]) if r else None


@lru_cache(maxsize=1)
def stats() -> dict:
    c = db()
    one = lambda q: c.execute(q).fetchone()[0]  # noqa: E731
    return {
        "entries": one("SELECT count(*) FROM hadith"),
        "english": one("SELECT count(*) FROM hadith WHERE text_en <> ''"),
        "collections": one("SELECT count(*) FROM collections"),
        "library": one("SELECT count(*) FROM kg.hadiths"),
        "library_books": one("SELECT count(*) FROM kg.books"),
        "library_graded": one("SELECT count(DISTINCT kg_id) FROM verdicts"),
        "chains": one("SELECT count(*) FROM kg.sanads"),
        "narrators": one("SELECT count(*) FROM lib.rawi WHERE gap IS NULL"),
        "explanations": one("SELECT count(*) FROM sx.explain"),
        "tiers": {str(r[0]): r[1] for r in c.execute("SELECT tier, count(*) FROM hadith GROUP BY 1")},
    }
