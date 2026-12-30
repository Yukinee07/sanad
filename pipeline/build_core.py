"""Build data/build/core.db: the collections people read, with everything mapped.

Joins between sources are made by comparing text (pipeline.align), never by
number, and a join that is not clearly right is left out. Grades are only ever
copied from a named scholar; see `load_grades` for the ones that were rejected
because the public datasets credit them to the wrong person.
"""

from __future__ import annotations

import csv
import hashlib
import json
import math
import os
import re
import sqlite3
import sys
import time
from collections import Counter, defaultdict
from multiprocessing import Pool
from pathlib import Path

from app.text import ar_compare_tokens, ar_norm, attribution, chain_note, en_fold, split_note, teller, tidy
from app.verdicts import ACCEPTED, WEAK, classify_en, classify_ruling, combine, in_english
from pipeline.align import align, most
from pipeline.printed import settle

ROOT = Path(__file__).resolve().parent.parent
RAW, BUILD = ROOT / "data" / "raw", ROOT / "data" / "build"
KG = RAW / "hadith-kg" / "hadith-kg.db"
MIN_CONTAIN = 0.72

# id, engine file, English, Arabic, author, author (ar), died AH, kind, library book id
COLLECTIONS = [
    ("bukhari", "bukhari", "Sahih al-Bukhari", "صحيح البخاري", "Muhammad ibn Isma'il al-Bukhari", "محمد بن إسماعيل البخاري", 256, "sahih", 1),
    ("muslim", "muslim", "Sahih Muslim", "صحيح مسلم", "Muslim ibn al-Hajjaj", "مسلم بن الحجاج النيسابوري", 261, "sahih", 2),
    ("abudawud", "abudawud", "Sunan Abi Dawud", "سنن أبي داود", "Abu Dawud al-Sijistani", "أبو داود السجستاني", 275, "sunan", 4),
    ("tirmidhi", "tirmidhi", "Jami' al-Tirmidhi", "جامع الترمذي", "Muhammad ibn 'Isa al-Tirmidhi", "محمد بن عيسى الترمذي", 279, "sunan", 3),
    ("nasai", "nasai", "Sunan al-Nasa'i", "سنن النسائي", "Ahmad ibn Shu'ayb al-Nasa'i", "أحمد بن شعيب النسائي", 303, "sunan", 5),
    ("ibnmajah", "ibnmajah", "Sunan Ibn Majah", "سنن ابن ماجه", "Muhammad ibn Yazid Ibn Majah", "محمد بن يزيد ابن ماجه", 273, "sunan", 6),
    ("malik", "malik", "Muwatta Malik", "موطأ مالك", "Malik ibn Anas", "مالك بن أنس", 179, "muwatta", 8),
    ("ahmad", "ahmed", "Musnad Ahmad", "مسند أحمد", "Ahmad ibn Hanbal", "أحمد بن حنبل", 241, "musnad", 9),
    ("darimi", "darimi", "Sunan al-Darimi", "سنن الدارمي", "'Abd Allah ibn 'Abd al-Rahman al-Darimi", "عبد الله بن عبد الرحمن الدارمي", 255, "sunan", 7),
    ("adab", "aladab_almufrad", "Al-Adab al-Mufrad", "الأدب المفرد", "Muhammad ibn Isma'il al-Bukhari", "محمد بن إسماعيل البخاري", 256, "topical", 335),
    ("shamail", "shamail_muhammadiyah", "Al-Shama'il al-Muhammadiyya", "الشمائل المحمدية", "Muhammad ibn 'Isa al-Tirmidhi", "محمد بن عيسى الترمذي", 279, "topical", 264),
    ("riyadussalihin", "riyad_assalihin", "Riyad al-Salihin", "رياض الصالحين", "Yahya ibn Sharaf al-Nawawi", "يحيى بن شرف النووي", 676, "selection", None),
    ("bulugh", None, "Bulugh al-Maram", "بلوغ المرام", "Ibn Hajar al-'Asqalani", "ابن حجر العسقلاني", 852, "selection", None),
    ("mishkat", None, "Mishkat al-Masabih", "مشكاة المصابيح", "Al-Khatib al-Tabrizi", "الخطيب التبريزي", 741, "selection", None),
    ("nawawi40", "nawawi40", "Forty Hadith of al-Nawawi", "الأربعون النووية", "Yahya ibn Sharaf al-Nawawi", "يحيى بن شرف النووي", 676, "selection", None),
    ("qudsi40", "qudsi40", "Forty Hadith Qudsi", "الأحاديث القدسية", "Compiled selection", "مختارات", None, "selection", None),
    ("shahwaliullah40", "shahwaliullah40", "Forty Hadith of Shah Waliullah", "أربعون الشاه ولي الله", "Shah Waliullah al-Dihlawi", "شاه ولي الله الدهلوي", 1176, "selection", None),
]
PRIMARY = [c for c in COLLECTIONS if c[7] != "selection"]
SELECTIONS = [c for c in COLLECTIONS if c[7] == "selection"]


def engine(name: str) -> dict:
    return json.loads((RAW / "engine" / "by_book" / f"{name}.json").read_text(encoding="utf-8"))


def ohd() -> sqlite3.Connection:
    c = sqlite3.connect(f"file:{(RAW / 'open-hadith-data' / 'hadiths.db').as_posix()}?mode=ro", uri=True)
    c.row_factory = sqlite3.Row
    return c


def good(m) -> bool:
    return bool(m) and max(m["ca"], m["cb"]) >= MIN_CONTAIN


# --- texts ----------------------------------------------------------------

AR_JUNK = re.compile("[\u200b-\u200f\u202a-\u202e\u2066-\u2069\ufeff]")


def clean_ar(s: str) -> str:
    return tidy(AR_JUNK.sub("", s or ""))


def honorifics(ar: str) -> str:
    """The digital al-Darimi has the letters K and G where its font drew the blessings
    after the Prophet's and Allah's names, and L with a number at manuscript leaves."""
    s = re.sub(r"\s+L\d+", "", ar)
    s = re.sub(r"\s+K(?=[\s:.,\"]|$)", " صلى الله عليه وسلم", s)
    return re.sub(r"\s+G(?=[\s:.,\"]|$)", "", s)


def merge_lead(rows: list[dict]) -> None:
    """The source splits off the opening as "narrator". When that part is long it
    holds the narration itself ("... cursed the one who accepts usury and he said:"),
    so it is put back in front of the text it was cut from."""
    for r in rows:
        if r["narrator"] and (len(r["narrator"].split()) > 14 or not r["en"]):
            r["en"], r["narrator"] = f"{r['narrator']} {r['en']}".strip(), ""


def restore_lost(cid: str, rows: list[dict]) -> int:
    """A few translations lost a passage in one copy but not in the newer one."""
    words = lambda t: re.findall(r"[a-z0-9]+", t.lower())  # noqa: E731
    seen = Counter(r["num"] for r in rows)
    newer = {r["n"]: r["t"] for r in ohd().execute("SELECT hadith_number n, text_en t FROM hadiths WHERE collection_id=?", (cid,))}
    n = 0
    for r in rows:
        other = newer.get(r["num"])
        if not other or seen[r["num"]] > 1:
            continue
        a, b = Counter(words(f"{r['narrator']} {r['en']}")), Counter(words(other))
        na, nb = sum(a.values()), sum(b.values())
        if na and sum((a & b).values()) / na > 0.9 and nb - na >= 8 and nb > na * 1.12:
            r["en"], r["narrator"], n = tidy(other), "", n + 1
    return n


# Read by hand and confirmed against the chain. The Arabic is the original.
NAMES_DIFFER = {
    "bukhari": "2715 7204 4670 6433 6931 5014 3997 2170 3585 4325 4662 6438", "muslim": "989a 2732a 963d 138a 173 443b 576 1289a 51 891a 1092a 1159m 2110b 2352b 2476a 2666 2899b 2899c 356a",
    "abudawud": "4339 3498 5109 231 4075 78 1589 2870 155 593 1110 1665 2603 2747", "tirmidhi": "2776 3653 3275 2797 1671",
    "nasai": "2585 3243 4906 4674 2512 4780 3413 1037 5529 691", "ibnmajah": "497 3932 239 161 2335 2468 4156 1826 3597", "adab": "333",
}
ENGLISH_ELSEWHERE = {"abudawud": "4551 4552 4553 4554", "nasai": "2768"}
TRANSLATOR_ADDS = {"bukhari": "1447"}  # the measure of gold is not in the Arabic
# The translation of a neighbour runs into this one. Everything outside the pattern is his.
RUNS_ON = {("ibnmajah", "2239"): r"It was narrated from Abu Hurairah that[\s\S]*", ("nasai", "2473"): r"^[\s\S]*?(?=\[1\] 2476\.)"}


def load_rows(coll) -> list[dict]:
    rows = _load_rows(coll)
    if coll[1] and coll[0] in ("bukhari", "muslim", "abudawud", "tirmidhi", "nasai", "ibnmajah"):
        restored = restore_lost(coll[0], rows)
        if restored:
            print(f"  {coll[0]}: {restored} translation(s) restored from the newer copy", flush=True)
    for r in rows:
        if rx := RUNS_ON.get((coll[0], r["num"])):
            m = re.search(rx, r["en"])
            r["en"], r["narrator"] = m.group(0).strip(), r["narrator"] if m.start() == 0 else ""
        r["note"] = (
            "names_differ" if r["num"] in NAMES_DIFFER.get(coll[0], "").split()
            else "english_elsewhere" if r["num"] in ENGLISH_ELSEWHERE.get(coll[0], "").split()
            else "translator_adds" if r["num"] in TRANSLATOR_ADDS.get(coll[0], "").split() else None
        )
    merge_lead(rows)
    for r in rows:
        r["en"], r["note_en"] = split_note(r["en"]) if coll[0] != "mishkat" else (r["en"], None)
    return rows


def fingerprint(rows: list[dict]) -> str:
    """Rulings are stored by position in these rows; this proves the rows are still the same."""
    return hashlib.sha1("\n".join(f"{r['num']}|{ar_norm(r['ar'])[:90]}" for r in rows).encode()).hexdigest()


_FOOTNOTE = re.compile(r"\s*(?:\(\s*\d{1,4}\s*\)\s*)?[.\s]*\d{1,2}\s*-\s*(?=\S)")


def vowelled(s: str) -> float:
    letters = len(re.findall("[\u0621-\u064a\u0671]", s))
    return len(re.findall("[\u064b-\u0652\u0670]", s)) / letters if letters > 3 else 0.0


def without_footnotes(ar: str) -> str:
    """The editor's footnotes run on after the narration ("... . 11 - sahih. Recorded by
    Abu Dawud (531)"). The narration is printed with all its vowels, the notes without."""
    for m in _FOOTNOTE.finditer(ar):
        if vowelled(ar[max(0, m.start() - 70) : m.start()]) > 0.3 and vowelled(ar[m.end() : m.end() + 45]) < 0.2:
            ar = ar[: m.start()]
            break
    # what is left of the notes in the text are their numbers
    return re.sub(r"[ \t]{2,}", " ", re.sub(r"\(\s*\d{1,4}\s*\)|(?<!\S)\d{1,2}(?!\S)", " ", ar)).strip()


def _load_rows(coll) -> list[dict]:
    cid, fname, *_ = coll
    if fname:
        b = engine(fname)
        chap = {c["id"]: c for c in b["chapters"]}
        rows = []
        for h in b["hadiths"]:
            c = chap.get(h.get("chapterId"), {})
            en = h["english"]
            rows.append(
                {
                    "num": h.get("citation"), "book_no": h.get("chapterId"),
                    "book_en": c.get("english") or "", "book_ar": c.get("arabic") or "",
                    "narrator": tidy(en.get("narrator")), "en": tidy(en.get("text")), "ar": clean_ar(h.get("arabic")),
                    "raw_grades": en.get("grades") or [],
                }
            )
        if cid == "darimi":  # the introduction (nos. 1 to 649) was filed after everything else
            for r in rows:
                r["ar"] = honorifics(r["ar"])
                if r["book_no"] == 0:
                    r["book_en"], r["book_ar"] = "Introduction", "المقدمة"
            rows.sort(key=lambda r: r["book_no"] != 0)
        return rows
    rows = []
    for r in ohd().execute(
        "SELECT h.*, b.book_number bn, b.name_en ben, b.name_ar bar FROM hadiths h LEFT JOIN books b ON b.id=h.book_id "
        "WHERE h.collection_id=? ORDER BY CAST(h.hadith_number AS INT), h.id", (cid,)
    ):
        en = tidy(r["text_en"])
        en = re.sub(r"^(.{8,90}?:)\s*\1", r"\1", en)  # the narrator line is doubled in this source
        ar = clean_ar(r["text_ar"])
        if cid == "bulugh":
            ar = without_footnotes(ar)
        rows.append(
            {"num": r["hadith_number"], "book_no": r["bn"], "book_en": r["ben"] or "", "book_ar": r["bar"] or "",
             "narrator": "", "en": en, "ar": ar, "raw_grades": []}
        )
    return rows


# --- grades ---------------------------------------------------------------
#
# Rejected attributions (measured on this data, see docs/METHODOLOGY.md):
#  * Muhammad Muhyi al-Din Abd al-Hamid, Abd al-Fattah Abu Ghuddah, Muhammad
#    Fu'ad Abd al-Baqi and Ahmad Shakir: these match al-Albani 98 to 99 percent
#    of the time, against 66 to 83 percent between scholars who really graded
#    independently. They edited the printed texts to which al-Albani's verdicts
#    were later appended, and the digital Abu Dawud still labels them so.
#  * Bashshar Awwad Ma'ruf on al-Tirmidhi: this is al-Tirmidhi's own remark from
#    the body of the book. It is read from the text itself instead.
KEEP = {
    "Al-Albani": "Al-Albani",
    "Zubair Ali Zai": "Zubair Ali Zai",
    "Zubair `Aliza'i": "Zubair Ali Zai",
    "Shuaib Al Arnaut": "Shu'ayb al-Arna'ut",
    "Darussalam": "Darussalam edition",
    "Salim al-Hilali": "Salim al-Hilali",
}
# Darussalam's gradings of the Sunan are the work of Zubair Ali Zai, so there the
# two are one vote. Its Musnad Ahmad is graded by others: some of its labels name
# Ahmad Shakir, and it agrees with al-Arna'ut no more than independent scholars do.
VOTER = {"Darussalam edition": "Zubair Ali Zai"}
SUNAN = {"abudawud", "tirmidhi", "nasai", "ibnmajah"}

# In a few hundred entries of three books the Darussalam grading was left standing
# in the text, "... in its corners." (Sahih) Chatper 131. The next heading". Those
# entries have no grading of their own on record: this is it, put back in place.
_LEFT_IN = re.compile(r"\s*\(\s*(sahih|hasan|da['’]?if)( (?:mawquf|maqtu|jiddan))?\s*(?:\)|$)", re.I)
_NEXT_HEADING = re.compile(r"\s*Cha(?:pter|tper|per) \d+(?:\.\s+[A-Z][\s\S]*|[a-z]?\s*)$")


def grading_in_text(r: dict) -> int:
    found = [m for m in _LEFT_IN.finditer(r["en"]) if not re.match(r"\s*(?:sahih|hasan|gharib)", r["en"][m.end() :], re.I) and not re.search(r"\b(?:is|a|as|hadith)$", r["en"][: m.start()], re.I)]
    if len(found) != 1:
        return 0
    m = found[0]
    label = {"s": "Sahih", "h": "Hasan", "d": "Da'if"}[m.group(1)[0].lower()] + (m.group(2) or "").title()
    known = [g for g in r["raw_grades"] if g["name"] == "Darussalam" and g["grade"].strip(" -")]
    if known and classify_en(known[0]["grade"]) != classify_en(label):
        return 0  # it belongs to something else in the entry
    a, b = r["en"][: m.start()].rstrip(), r["en"][m.end() :]
    r["en"] = a + (b.strip() if not re.search(r"\w", b) else ("\n\n" if "\n" in b[: len(b) - len(b.lstrip())] else " ") + b.lstrip())
    if known:
        return 0
    r["raw_grades"].append({"name": "Darussalam", "grade": label})
    return 1


def neat(label: str) -> str:
    s = re.sub(r"\s+", " ", label).replace("[ ", "[").strip(" -")
    if s.startswith("[") and s.endswith("]") and s.count("[") == 1:
        s = s[1:-1]
    return s.strip(" ,;")
FAWAZ = {"abudawud", "tirmidhi", "nasai", "ibnmajah", "malik"}


def ruling_only(words: str, cls: str | None) -> str:
    """The ruling and its reason, without the list of other books that follows it. If
    what is left would say something else than the whole note, the note is kept whole."""
    s = re.split(r"\s*(?:[.،؛]\s*)?(?:وأخرجه|وأخرج |وهو في|وانظر|وسيأتي|وينظر|رواه |أخرجه[ :]|وسيرد|وقد سلف|\u003d)", words)[0].strip(" .،؛:=")
    s = s if len(s) >= 4 else words
    s = s if len(s) <= 240 else s[:240].rsplit(" ", 1)[0] + " …"
    return s if classify_ruling(s) == cls or classify_ruling(words) != cls else words


def printed_rulings(cid: str, rows_are: str) -> dict[int, list[dict]]:
    """What scholars wrote under each narration in their own editions (pipeline/printed.py)."""
    p = json.loads((BUILD / "printed.json").read_text(encoding="utf-8"))
    assert p["rows"].get(cid) in (None, rows_are), f"printed.json was made for other {cid} rows: run pipeline.printed again"
    return {
        i: [{"grader": who, "label": in_english(x["ar"], x["cls"]), "ar": ruling_only(x["ar"], x["cls"]), "cls": x["cls"], "kind": "scholar", "edition": p["editions"][x["key"]]} for who, x in people.items()]
        for i, people in settle(p["rulings"].get(cid, [])).items()
    }


def load_grades(cid: str, rows: list[dict]) -> tuple[list[list[dict]], Counter]:
    stats: Counter = Counter()
    votes = [defaultdict(list) for _ in rows]  # grader -> [(label, source)]
    for i, r in enumerate(rows):
        for g in r["raw_grades"]:
            name = KEEP.get(g["name"])
            if name and re.search("[a-z]", g["grade"], re.I) and "eisa" not in g["grade"].lower():
                votes[i][name].append((neat(g["grade"]), "A"))
            elif g["name"]:
                stats["rejected attribution"] += 1
    if cid in FAWAZ:
        ara = json.loads((RAW / "hadith-api" / "editions" / f"ara-{cid}.json").read_text(encoding="utf-8"))["hadiths"]
        info = {h["hadithnumber"]: h["grades"] for h in json.loads((RAW / "hadith-api" / "info.json").read_text(encoding="utf-8"))[cid]["hadiths"]}
        for i, m in enumerate(align([r["ar"] for r in rows], [h["text"] for h in ara])):
            if good(m) and m["score"] > 0.9:
                for g in info.get(ara[m["j"]]["hadithnumber"], []):
                    name = KEEP.get(g["name"])
                    if name and re.search("[a-z]", g["grade"], re.I) and "eisa" not in g["grade"].lower():
                        votes[i][name].append((neat(g["grade"]), "B"))
        by_num = {}
        for r in ohd().execute("SELECT hadith_number n, grade_en g, text_ar t FROM hadiths WHERE collection_id=? AND grade_en<>''", (cid,)):
            m = re.match(r"(.+?)\s*\(([^()]*)\)\s*$", r["g"])
            if m and KEEP.get(m.group(2)):
                by_num[r["n"]] = (KEEP[m.group(2)], m.group(1).strip(" ]"), set(ar_compare_tokens(r["t"] or "")))
        dup = Counter(r["num"] for r in rows)
        for i, r in enumerate(rows):
            if r["num"] in by_num and dup[r["num"]] == 1 and re.search("[a-z]", by_num[r["num"]][1], re.I):
                who, label, theirs = by_num[r["num"]]
                mine = set(ar_compare_tokens(r["ar"]))
                if len(mine & theirs) >= 0.7 * max(1, min(len(mine), len(theirs))):  # the number alone is not enough
                    votes[i][who].append((label, "C"))
                else:
                    stats["dropped: same number, other text"] += 1
    out = []
    for v in votes:
        gs = []
        for name, labels in v.items():
            cls = Counter(classify_en(l) for l, _ in labels)
            top = cls.most_common()
            if len(top) > 1 and top[0][1] == top[1][1] and None not in (top[0][0], top[1][0]):
                stats["dropped: sources disagree on what this scholar said"] += 1
                continue
            if len(top) > 1:
                stats["settled by majority of sources"] += 1
            win = next((c for c, _ in top if c is not None), None) if top[0][0] is None else top[0][0]
            label = max((l for l, _ in labels if classify_en(l) == win), key=len)
            gs.append({"grader": name, "label": label, "cls": win, "kind": "scholar"})
        out.append(gs)
    # The scholar's printed words come before a label that someone made from them.
    printed = printed_rulings(cid, fingerprint(rows))
    for i, gs in enumerate(out):
        mine = printed.get(i, [])
        said = {g["grader"]: g for g in mine if g["cls"]}
        for g in gs:
            if (p := said.get(g["grader"])) and g["cls"]:
                a, b = ({"ok"} if c in ACCEPTED else {"weak"} if c in WEAK else {"part"} for c in (p["cls"], g["cls"]))
                stats["label corrected from the print" if a != b else "label confirmed by the print"] += 1
        out[i] = mine + [g for g in gs if g["grader"] not in {x["grader"] for x in mine}]
    return out, stats


TIRMIDHI_WORDS = {"حسن": "Hasan", "صحيح": "Sahih", "غريب": "Gharib", "ضعيف": "Da'if", "منكر": "Munkar", "مرسل": "Mursal"}


_RULING = r"((?:(?:حسن|صحيح|غريب|ضعيف|منكر|مرسل) )+)"
_OWN = re.compile(r"(?:هذا حديث|قال ابو عيسي و?حديث ((?:\S+ ){1,9}?)حديث) " + _RULING)
_ALSO_OWN = re.compile(r" و?حديث ((?:\S+ ){1,9}?)(?:(?:في )?هذا |هو )*حديث " + _RULING)


def about_this_one(name: str, ar: str) -> bool:
    """"Hadith 'A'isha is hasan sahih" under a narration told by Jabir is about another
    text. The person named must be named in this narration too, or stand behind
    "from his father", "from his grandfather"."""
    plain = lambda ws: [_NAME.get(w[1:] if w.startswith("و") and len(w) > 3 else w, w[1:] if w.startswith("و") and len(w) > 3 else w) for w in ws]  # noqa: E731
    who = plain(name.split())
    t, chain = plain(told(ar).split()), chain_part(ar_compare_tokens(ar))
    if contains(t, who[:2]) or len(who) == 1 and who[0] in t or len(who) > 1 and who[1] in ("في", "هذا", "حين", "عن", "ان", "ابو") and who[0] in t:
        return True
    if " جده " in chain:
        return who[0] == "جد" or " شعيب " not in chain or who[:3] == ["عبد", "الله", "ابن"] and who[3:4] == ["عمرو"]
    if re.search(r" (?:ابيه|ابي|عمه|امه|اخيه) ", chain):
        return True
    return who[:2] == ["ابن", "مسعود"] and " عبد الله " in chain


def tirmidhi_own(ar: str) -> dict | None:
    """The compiler's own remark on this narration, quoted from the text: "this is
    a hasan sahih hadith". The first one counts; later ones discuss other routes."""
    t = " " + ar_norm(ar) + " "
    m = _OWN.search(t)
    if m and m.group(1) and not about_this_one(m.group(1), ar):
        m = next((x for x in _ALSO_OWN.finditer(t) if about_this_one(x.group(1), ar)), None)
    if not m:
        return None
    words = m.group(2).split()
    label = " ".join(TIRMIDHI_WORDS[w] for w in words)
    cls = "hasan_sahih" if {"حسن", "صحيح"} <= set(words) else classify_en(" ".join(w for w in label.split() if w != "Gharib"))
    return {"grader": "Al-Tirmidhi (his own remark in the text)", "label": label, "cls": cls, "kind": "compiler", "ar": " ".join(words)}


# --- chapter headings -----------------------------------------------------

LK = {"bukhari": "Bukhari", "muslim": "Muslim", "abudawud": "AbuDaud", "tirmidhi": "Tirmizi", "nasai": "Nesai", "ibnmajah": "IbnMaja"}


def load_chapters(cid: str, rows: list[dict]) -> int:
    if cid not in LK:
        return 0
    csv.field_size_limit(10**8)
    lk = []
    files = sorted((RAW / "lk" / LK[cid]).glob("Chapter*.csv"), key=lambda p: float(re.sub(r"[^\d.]", "", p.stem) or 0))
    for f in files:
        with open(f, encoding="utf-8-sig", newline="") as fh:
            lk += [r for r in csv.DictReader(fh) if (r.get("Arabic_Hadith") or "").strip()]
    n = 0
    for r, m in zip(rows, align([r["ar"] for r in rows], [x["Arabic_Hadith"] for x in lk])):
        if good(m) and m["score"] > 0.9:
            x = lk[m["j"]]
            en, ar = (x["Section_English"] or "").strip(), (x["Section_Arabic"] or "").strip()
            if en and en != "nan":
                r["chap_en"], n = tidy(re.sub(r"^Chapter:?\s*", "", en)), n + 1
            if ar and ar != "nan":
                r["chap_ar"] = clean_ar(ar)
    return n


# --- chains ---------------------------------------------------------------


def contains(hay: list[str], needle: list[str]) -> bool:
    k = len(needle)
    return any(hay[i : i + k] == needle for i in range(len(hay) - k + 1)) if k else False


def named_here(con, kg_id: int, nass: str, core_ar: str) -> tuple[dict, set]:
    """Which of the people the library finds in a record are named in our entry (and
    how far into it), and which people it finds at all."""
    drop = lambda t: [x[1:] if x.startswith("و") and len(x) > 3 else x for x in t.split()]  # noqa: E731
    hay = drop(ar_norm(core_ar))
    at: dict[int, int] = {}
    named = set()
    for rid, a, b in con.execute("SELECT rawi_id, start, end FROM hadith_rawis WHERE hadith_id=? AND rawi_id IS NOT NULL", (kg_id,)):
        w = drop(ar_norm(nass[a:b]))
        named.add(rid)
        # "He did not mention Maymuna" names her, but nobody tells it from her
        i = next((i for i in range(len(hay) - len(w) + 1) if hay[i : i + len(w)] == w and "يذكر" not in hay[max(0, i - 3) : i]), None) if w else None
        if i is not None:
            at[rid] = min(i, at.get(rid, i))
    return at, named


# Read by hand: the only recorded chain belongs to a remark after the narration.
CHAIN_OF_A_REMARK = {("tirmidhi", "820"), ("bukhari", "2340"), ("bukhari", "1515")}


GAP = 30000  # from here on the library's numbers stand for a break in the chain, not for a person


def pick_chains(con, kg_id: int, nass: str, core_ar: str, shared: bool):
    """The recorded chains that belong to this entry, as (chain, place), the one it is
    mainly told by first: `place` is where the person at its head is first named.

    One library record can cover several numbered entries (Muslim 8a, 8b, ...), and
    now and then it holds a neighbour's chain. A chain is shown only if the people
    in it are named in the entry's own text, the compiler's direct teacher first. And
    where one ends with a Companion whom the entry names, those that end with someone
    it does not name belong to the neighbour ("bukhari 648" is Abu Hurayra's, 649 Ibn 'Umar's).
    """
    san = [r[0] for r in con.execute("SELECT id FROM sanads WHERE hadith_id=? ORDER BY id", (kg_id,))]
    if not san:
        return [], 0
    at, named = named_here(con, kg_id, nass, core_ar)
    keep, likely, head, opens, whole = [], [], {}, {}, set()
    for s in san:
        ids = [r[0] for r in con.execute("SELECT rawi_id FROM sanad_rawis WHERE sanad_id=? AND pos>0 ORDER BY pos", (s,))]
        head[s], opens[s] = ids[-1] if ids else GAP, min((at[i] for i in ids if i in at), default=9999)
        known = [i for i in ids if i in named]
        share = sum(i in at for i in known) / len(known) if known else 0.0
        if share == 1 and len(known) >= 3 and ids[0] in at:
            whole.add(s)
        if ids and (ids[0] in at or not shared and ids[0] not in named) and share >= (0.34 if shared else 0.6):
            keep.append((s, at.get(ids[-1], 9999)))
        elif known and known[-1] in at and share >= 0.5:
            likely.append((s, at.get(ids[-1], 9999)))
    if keep and all(head[s] >= GAP for s, _ in keep):
        # Only a broken chain so far. If another one opens the entry, the broken one comes
        # from a remark after it: "al-Layth told it without mentioning Abu Hurayra".
        first = min(opens[s] for s, _ in keep)
        keep += [x for x in likely if head[x[0]] in at and opens[x[0]] < first]
    found = keep or likely
    first = min((opens[s] for s, _ in found), default=0)
    if (shared or len(core_ar) < 0.8 * len(nass)) and any(head[s] in at or s in whole and opens[s] == first for s, _ in found):
        found = [x for x in found if head[x[0]] in at or head[x[0]] >= GAP or head[x[0]] not in named]
    found = sorted(found, key=lambda x: (x[1], x[0]))
    return found, int(not keep and shared and bool(likely))


INFERRED: dict[int, list[int]] = {}


def read_from_text(con, kg_id: int, nass: str, core_ar: str) -> list[int] | None:
    """A chain worked out from the names in the text (isnad-graph-lab), for records
    without one. Everyone in it must be named in this very entry."""
    if not INFERRED:
        import duckdb

        q = f"SELECT hadith_id, path FROM '{(RAW / 'isnad-graph-lab' / 'chains.parquet').as_posix()}' WHERE provenance = 'inferred' AND len(path) > 1"
        INFERRED.update({h: list(p) for h, p in duckdb.sql(q).fetchall()})
    path = INFERRED.get(kg_id)
    if not path:
        return None
    at, named = named_here(con, kg_id, nass, core_ar)
    # path runs from the Companion down to the compiler's own teacher
    return path if path[0] in at and all(i in at for i in path if i in named) else None


def build_primary(coll):
    t0 = time.time()
    cid, _, *_, kind, kg_book = coll
    rows = load_rows(coll)
    if cid == "malik":  # legal opinions with no Arabic narration are not hadith
        rows = [r for r in rows if r["ar"]]
        # the Muwatta is cited by book and hadith, and sunnah.com addresses it that way
        o = [r for r in ohd().execute("SELECT in_book_reference b, text_ar t FROM hadiths WHERE collection_id='malik' ORDER BY CAST(hadith_number AS INT), id")]
        for r, m in zip(rows, align([r["ar"] for r in rows], [x["t"] for x in o])):
            at = re.match(r"Book (\d+), Hadith (\d+)$", o[m["j"]]["b"] or "") if good(m) and m["score"] > 0.9 else None
            if at:
                r["num"] = f"{at.group(1)}/{at.group(2)}"
    put_back = sum(grading_in_text(r) for r in rows) if cid in ("tirmidhi", "nasai", "ibnmajah") else 0
    if cid in ("nasai", "mishkat"):
        for r in rows:
            r["en"] = _NEXT_HEADING.sub("", r["en"])
    grades, stats = load_grades(cid, rows)
    stats["gradings recovered from the text"] = put_back
    n_chap = load_chapters(cid, rows)
    con = sqlite3.connect(f"file:{KG.as_posix()}?mode=ro", uri=True)
    lib = con.execute("SELECT id, nass, group_id, type_no FROM hadiths WHERE book_id=? ORDER BY no_inbook, id", (kg_book,)).fetchall()
    matches = align([r["ar"] for r in rows], [x[1] for x in lib])
    uses = Counter(m["j"] for m in matches if good(m))
    ambiguous = 0
    for r, g, m in zip(rows, grades, matches):
        r["grades"] = g
        if cid == "tirmidhi" and (own := tirmidhi_own(r["ar"])):
            r["grades"].append(own)
        r["kg"], r["sanads"] = None, []
        if good(m):
            kid, nass, gid, typ = lib[m["j"]]
            r.update(kg=kid, group=gid, type_no=attribution(typ, r["ar"]), kg_score=round(max(m["ca"], m["cb"]), 3))
            r["sanads"], amb = pick_chains(con, kid, nass, r["ar"], uses[m["j"]] > 1) if (cid, r["num"]) not in CHAIN_OF_A_REMARK else ([], 0)
            r["shared"], ambiguous = amb, ambiguous + amb
            if not r["sanads"] and (cid, r["num"]) not in CHAIN_OF_A_REMARK:
                r["path"] = read_from_text(con, kid, nass, r["ar"])
            if (cid, r["num"]) in RELAYED:
                r["type_no"] = None
        r.pop("raw_grades", None)
    return cid, rows, dict(stats), n_chap, ambiguous, round(time.time() - t0, 1)


# --- selections (Riyad al-Salihin and the like) ----------------------------

NAMED = [
    ("bukhari", r"متفق عليه|البخاري|الشيخان|bukhari|agreed upon"), ("muslim", r"متفق عليه|مسلم|الشيخان|\bmuslim\b|agreed upon"),
    ("abudawud", r"ابو داود|dawud|da'ud"), ("tirmidhi", r"الترمذي|tirmidh"), ("nasai", r"النساي|nasa'?i"),
    ("ibnmajah", r"ابن ماجه|majah"), ("ahmad", r"احمد|ahmad"), ("malik", r"مالك|\bmalik\b"), ("darimi", r"الدارمي|darimi"),
]


# Ibn Hajar's own abbreviations, explained in his introduction to Bulugh al-Maram.
SHORT_FOR = [
    ("السبعه", "bukhari muslim abudawud tirmidhi nasai ibnmajah ahmad"), ("السته", "bukhari muslim abudawud tirmidhi nasai ibnmajah"),
    ("الخمسه", "abudawud tirmidhi nasai ibnmajah ahmad"), ("الاربعه", "abudawud tirmidhi nasai ibnmajah"), ("الثلاثه", "abudawud tirmidhi nasai"),
]
_NAME = {"ابي": "ابو", "ابا": "ابو", "بن": "ابن"}


def as_name(w: str) -> str:
    """One form for a word of a name, wherever it stands: "wa-Abi", "Anasan"."""
    w = w[1:] if w.startswith("و") and len(w) > 3 and w not in ("وايل", "وهب", "واثله", "وابصه", "وليد") else w
    w = _NAME.get(w, w)
    return w[:-1] if w.endswith("ا") and len(w) > 3 else w


_END_OF_NAME = frozenset("قال قالت قالا قالوا ان انه انها عن مولي ام زوج و رضي خادم سبط صاحب ايضا يقول سمعت كان كانت دخلت خرج كنت".split())


def named_companion(ar: str) -> list[str]:
    """'Wa 'an Abi Muhammad al-Hasan ibn 'Ali ...': the ways in which the Companion an
    entry is told from is named: ["abu muhammad", "al-hasan ibn ali"]. Any one of
    them in the source's chain is enough."""
    t = [_NAME.get(w, w) for w in ar_compare_tokens(ar)[:16]]
    if t[1:3] == ["امير", "المومنين"]:
        del t[1:3]
    if not t or t[0] not in ("عن", "وعن") or t[1:2] in (["النبي"], ["رسول"]):
        return []
    name = []
    for k, w in enumerate(t[1:]):
        if w in _END_OF_NAME and not (w == "ام" and k == 0) or k and w[:1] == "و" and as_name(w) in ("ابن", "ابو", "عبد", "عن", "عايشه", "ام"):
            break  # "from 'A'isha and Ibn 'Umar"
        name.append(as_name(w))
    forms = []
    if len(name) >= 2 and name[0] in ("ابو", "ام"):
        k = 3 if name[1] == "عبد" else 2  # Abu 'Abd Allah
        forms.append(name[:k])
        name = name[k:]
    if len(name) >= 2 and (name[0] == "ابن" or name[0].startswith("عبد")):
        forms.append(name[: 4 if len(name) >= 4 and name[0].startswith("عبد") and name[2] == "ابن" else 2])
    elif len(name) >= 3 and name[1] == "ابن":
        forms.append(name[:3])
    elif name:
        forms.append(name[:1])
    return [" " + " ".join(f) + " " for f in forms]


_REMARKS = re.compile(r" (?:قال ابو (?:عيسي|داود|عبد الرحمن|عبد الله)|وفي الباب عن|هذا حديث (?:حسن|صحيح|غريب|مرسل)|حديث (?:\S+ ){1,6}حديث (?:حسن|صحيح|غريب)) ")


_MALIK = re.compile(r" (?:و?قال مالك|قال يحيي (?:و?سمعت|قال) مالكا?|و?سيل مالك) ")


def told(ar: str, cid: str = "") -> str:
    """The narration without the compiler's remarks after it, which can name and
    even quote other narrations."""
    t = " " + ar_norm(ar) + " "
    m = next((m for m in (_MALIK if cid == "malik" else _REMARKS).finditer(t) if m.start() > 0.25 * len(t)), None)
    return t[: m.start()] if m else t


def chain_part(toks: list[str]) -> str:
    """The names before the Prophet is first mentioned, where the Companion stands."""
    i = next((k for k, w in enumerate(toks) if k > 1 and w in ("رسول", "النبي", "نبي", "للنبي", "بالنبي")), min(len(toks), 45))
    names = [as_name(x) for x in toks[: max(i, 6)]]
    return " " + " ".join(names) + " | " + " ".join(x[1:] if x[0] in "لب" and len(x) > 4 else x for x in names) + " "


_KIN = re.compile(r" (?:ابيه|جده|عمه|عمته|امه|اخيه|اباه|خاله|خالته|جدته)(?: (?:عن|قال|قالت|ان|انه|انها|يقول|تقول|رضي|الله|عنه|عنها|انهما))* \|")  # at the end of the chain
_NOT_A_NAME = frozenset("abu abi ibn bin b bint al as ad an ar at the father mother daughter son wife may allah be pleased with him her them ra raa rad he she who also that this".split())


def name_marks(narrator: str, en: str) -> set[str]:
    """The consonants of the English teller's name: Hurairah, Huraira -> hrr."""
    words = re.findall(r"[a-z]+", re.sub(r"['`‘’]", "", en_fold(teller(narrator, en) or "")))
    return {m for w in words if w not in _NOT_A_NAME and (m := re.sub(r"(.)\1+", r"\1", re.sub("[aeiouyw]", "", w)).rstrip("h"))}


def told_by(who: list[str], chain: str) -> bool:
    if any(w in chain for w in who):
        return True
    if any("ابن مسعود " in w for w in who) and " عبد الله " in chain:
        return True  # in Kufan chains plain 'Abd Allah is Ibn Mas'ud
    # "Wa'il ibn Hujr" behind "from 'Alqama ibn Wa'il, from his father"
    return bool(_KIN.search(chain)) and any(f" {w.split()[0]} " in chain for w in who if w.split()[0] not in ("ابو", "ابن", "عبد", "ام"))


_SPELL = [(re.compile(r"bukh[aā]r[iīl!]", re.I), "bukhari"), (re.compile(r"\s+"), " ")]
# The anthology's own statement that the narration is in one of the two Sahihs.
_IN_SAHIH_EN = re.compile(
    r"[\[(]\s*(?:reported by |related by |also by )?(?:al- ?)?bukhari(?:\s*(?:and|&)\s*(?:al- ?)?muslim)?\b[^\])]{0,60}[\])]|[\[(]\s*(?:reported by |related by )?muslim\b[^\])]{0,40}[\])]"
    r"|(?:^|[.\"”’'\]) \[])\s*(?<!amount )(?<!is )(?<!was )(?<!were )agreed upon\b|\b(?:reported|related|transmitted|narrated) by (?:both )?(?:imam )?(?:al- ?)?(?:bukhari|muslim)\b"
    r"|\b(?:bukhari|muslim) (?:reported|transmitted|related|narrated) it\b"
)
_IN_SAHIH_AR = re.compile(r"متفق عليه|(?:رواه|اخرجه) (?:البخاري|مسلم|الشيخان)|في صحيحيهما")
_NOT_THERE = re.compile(
    r"adab al|adabul|mufrad|mu'?allaq|only traced|traced to the companion|saying of a companion|(?:its|the) (?:origin|basis|source) (?:is|of)|without a chain|in his (?:ta['’`]?rikh|history)|a version (?:of|by)|"
    r"اصله في|الادب المفرد|تعليقا|معلقا|موقوف|في تاريخه|وفي روايه|وللبخاري|ولمسلم"
)


def cites_a_sahih(en: str, ar: str) -> bool:
    e = en_fold(en)
    for rx, to in _SPELL:
        e = rx.sub(to, e)
    e, a = e[-150:], ar_norm(re.split(r"\n?\s*[1١]\s*-\s", ar)[0])[-110:]
    if _IN_SAHIH_EN.search(e) and not _NOT_THERE.search(e):
        return True
    return bool(_IN_SAHIH_AR.search(a)) and not _NOT_THERE.search(a)


# The two short collections were gone through by hand. These entries word their source
# freely, or add to it, so the rules below leave them alone; each was read against it.
BY_HAND = {
    "nawawi40": {
        "2": "muslim 8a", "5": "bukhari 2697", "7": "muslim 55a", "11": "tirmidhi 2518", "18": "tirmidhi 1987", "19": "tirmidhi 2516", "21": "muslim 38", "22": "muslim 15c",
        "28": "tirmidhi 2676", "32": "malik 36/31", "39": "ibnmajah 2045",
    },
    "qudsi40": {"27": "muslim 1887", "28": "bukhari 3463", "39": "muslim 2847"},
}
# Taken from books that are not here. Another anthology quotes the same narration, and
# its editor graded it there.
GRADED_IN = {("nawawi40", "30"): ("mishkat", "197"), ("nawawi40", "33"): ("bulugh", "1423"), ("nawawi40", "41"): ("mishkat", "167")}


def link_selections(primary: dict[str, list[dict]], sel: dict[str, list[dict]]) -> dict[str, tuple[int, int, int]]:
    """Tie each entry of an anthology to the narration it was taken from.

    Three things have to agree: the words, the Companion it is told from, and the
    collection the anthology itself cites. First pass: most of the entry's word
    trigrams occur in the source. Second pass, for short or abridged entries: the
    source must be in a cited collection and must contain nearly all of the
    entry's weight in rare words. An entry that fits nowhere stays without a source.
    """
    pool, inv, words = [], defaultdict(list), defaultdict(list)
    for cid, rows in primary.items():
        for r in rows:
            j = len(pool)
            toks = ar_compare_tokens(told(r["ar"], cid))
            s, w = frozenset(tuple(toks[i : i + 3]) for i in range(len(toks) - 2)), frozenset(toks)
            pool.append((cid, r, s, w, frozenset(zip(toks, toks[1:])), chain_part(toks)))
            for g in s:
                inv[g].append(j)
            for x in w:
                words[x].append(j)
    idf = {w: math.log(len(pool) / len(js)) for w, js in words.items()}
    top_idf = math.log(len(pool))
    out = {}
    for cid, rows in sel.items():
        n1 = n2 = 0
        before: list[str] = []
        for r in rows:
            r["source"] = None
            who, again = named_companion(r["ar"]), False
            if not who and (ar_compare_tokens(r["ar"][:40]) or [""])[0] in ("وعنه", "وعنها", "وعنهما"):
                who, again = before, True  # "and from him": the Companion of the entry before
            before = who
            text = re.split(r"و(?:في|فِي|فى|َفِي) ?رواي|وَفِي رِوَاي|(?:رواه|رَوَاهُ|أخرجه|أَخْرَجَهُ|مُتَّفَقٌ|متفق)", r["ar"])[0]
            toks = ar_compare_tokens(text)
            start = next((i for i, w in enumerate(toks[:14]) if w in ("قال", "يقول", "قالت", "ان", "انه")), 0)
            toks = toks[start:]
            s = frozenset(tuple(toks[i : i + 3]) for i in range(len(toks) - 2))
            if len(s) < 3:
                continue
            said = ar_norm(r["ar"])
            named = {k for k, rx in NAMED if re.search(rx, said + " " + en_fold(r["en"][-200:]))}
            named |= {k for w, ks in SHORT_FOR if re.search(rf"(?:رواه|اخرجه|و) ?{w}", said) for k in ks.split()} if cid == "bulugh" else set()
            ws, bi = set(toks), set(zip(toks, toks[1:]))
            total = sum(idf.get(w, top_idf) for w in ws)
            mine = name_marks(r["narrator"], r["en"])

            def teller_fits(j: int, whole: bool) -> bool | None:
                """True: told by the same Companion. False: by another. None: cannot tell."""
                _, src, *_, chain = pool[j]
                if told_by(who, chain):
                    return True
                if not again:
                    return False
                theirs = name_marks(src["narrator"], src["en"])
                if mine and theirs and not _KIN.search(chain):
                    return bool(mine & theirs) or (None if whole else False)
                return None if whole or _KIN.search(chain) else False

            hits: Counter = Counter()
            for g in s:
                js = inv.get(g)
                if js and len(js) < 600:
                    hits.update(js)
            best = None
            for j, _ in most(hits, 120):
                c2, _, ps, pw, *_ = pool[j]
                ca = len(s & ps) / len(s)
                if ca < 0.6 or len(s) < 5 and ca < 0.99 and c2 not in named:
                    continue
                same = teller_fits(j, ca >= 0.95) if who else None
                if same is False:
                    continue  # told by someone else: another narration, however alike the words
                cited = c2 in named
                if ca < (0.6 if cited and same else 0.72 if cited else 0.9 if named else 0.8):
                    continue
                # Alike only in common phrases ("the Prophet forbade ...")? Read by hand:
                # every wrong tie had 0.36 or less of the rare words, every right one 0.45 or more.
                cw = sum(idf.get(w, top_idf) for w in ws & pw) / total
                if cw < (0.42 if cited and same else 0.6):
                    continue
                key = (cited, bool(same), round(ca, 2), -list(primary).index(c2), -abs(len(ps) - len(s)))
                if best is None or key > best[0]:
                    best = (key, j, ca, cw)
            if best and (best[3] >= 0.7 or not named or not who):
                r["source"], r["source_score"], n1 = pool[best[1]][1], round(best[2], 3), n1 + 1
                continue
            if not named or total < 22 and not best:
                continue
            weight: Counter = Counter()
            for w in ws:
                js = words.get(w)
                if js and len(js) < 2500:
                    for j in js:
                        if pool[j][0] in named:
                            weight[j] += idf[w]
            ranked = []
            for j, _ in most(weight, 12):
                _, _, _, pw, pb, _ = pool[j]
                if who and not teller_fits(j, False):
                    continue
                cw, cb = sum(idf.get(w, top_idf) for w in ws & pw) / total, len(bi & pb) / max(1, len(bi))
                ranked.append((0.6 * cw + 0.4 * cb, cw, cb, j))
            ranked.sort(reverse=True)
            if ranked and ranked[0][1] >= 0.78 and ranked[0][2] >= (0.3 if best else 0.45):
                r["source"], r["source_score"], n2 = pool[ranked[0][3]][1], round(ranked[0][0], 3), n2 + 1
            elif best:
                r["source"], r["source_score"], n1 = pool[best[1]][1], round(best[2], 3), n1 + 1
        for r in rows:
            if r["source"] is None and (ref := BY_HAND.get(cid, {}).get(r["num"])):
                book, num = ref.split()
                r["source"], r["source_score"] = next(x for x in primary[book] if x["num"] == num), 1.0
        out[cid] = (n1, n2, len(rows))
    return out


# --- tiers ----------------------------------------------------------------

NOT_HIS = re.compile(r" (?:موقوفا?|مقطوعا?|من قوله|mauquf|mawquf|maqtu) ", re.I)


# Labelled a Companion's own words, but he is passing on the answer they were given.
RELAYED = {("muslim", "1887")}

# "Al-Layth said ..." without having heard it from him: the chain hangs (mu'allaq).
HANGS = re.compile(r"^(?:قال ابو عبد الله )?(?:قال )?و?(?:قال|يذكر|روي|رواه|زاد|تابعه) (?!لي |لنا |ابو عبد الله )")
# These open the same way and are not hanging. Read one by one: the chain is carried
# on from the entry before ("and Ibn Shihab said: Kharija told me"), or he heard it.
CARRIED_ON = frozenset(
    """4 649 695 979 1391 2010 2713 2887 3056 3342 3737 3827 3840 3906 3918 4174 4182 4232 4688 4954 4988 5051b 5127 5287 5337
    5455 5572 5573 5879 6113 6423 6540 6556 6574 6584 7051 7168""".split()
)
CARRIED_ON_FROM_HANGING = {"1108"}  # "and from Husayn", after a report that itself hangs


def hangs(r: dict) -> bool:
    """Al-Bukhari quotes it without his full chain (mu'allaq)."""
    return r["num"] not in CARRIED_ON and (bool(HANGS.search(ar_norm(r["ar"]))) or r["num"] in CARRIED_ON_FROM_HANGING)


def graded_where_quoted(sel: dict[str, list[dict]], own_print: dict[str, dict[int, list[dict]]]) -> int:
    """Al-Bukhari's name does not by itself vouch for what he leaves hanging. But where
    an anthology quotes the same narration from him, whole or nearly, its editor has
    ruled on it, and that ruling belongs with the narration."""
    n = 0
    for c in COLLECTIONS:
        for pos, r in enumerate(sel.get(c[0], ())):
            src = r["source"]
            if src is None or src["coll"] != "bukhari" or not hangs(src):
                continue
            its, quoted = set(ar_compare_tokens(src["ar"])), set(ar_compare_tokens(r["ar"]))
            if len(its & quoted) < 0.4 * len(its):
                continue  # only a phrase of it is quoted: the ruling says nothing of the rest
            for g in own_print[c[0]].get(pos, []):
                if g["cls"] and not any(x["grader"] == g["grader"] for x in src["grades"]):
                    src["grades"].append({**g, "edition": f"{g['edition']}, no. {r['num']}"})
                    n += 1
    return n


def assign_tier(cid: str, r: dict) -> None:
    """The group a narration is listed under, from its gradings alone."""
    r["flags"] = [r["note"]] if r.get("note") else []
    if cid == "muslim" and r["book_no"] == 0:
        r.update(tier=6, basis="muslim_intro", agree=1)
        return
    if cid == "bukhari" and hangs(r):
        r["flags"].append("muallaq")
        if not any(g["kind"] == "scholar" and g["cls"] for g in r["grades"]):
            r.update(tier=6, basis="muallaq", agree=1)
            return
    elif cid in ("bukhari", "muslim"):
        r.update(tier=1, basis="consensus", agree=1)
        return
    votes = {}
    for g in r["grades"]:
        if g["kind"] == "scholar" and g["cls"]:
            who = VOTER.get(g["grader"], g["grader"]) if r.get("from_coll", cid) in SUNAN else g["grader"]
            if who not in votes or g["grader"] == who:
                votes[who] = g["cls"]
                if g["cls"] in ACCEPTED and r.get("type_no") in (0, 1) and NOT_HIS.search(" " + " ".join(ar_norm(g.get("ar") or g["label"]).split()[:7]) + " "):
                    votes[who] = "partial"  # sound as a Companion's words, while the text gives them to the Prophet
    if votes:
        tier, _, same = combine(list(votes.values()))
        # Every grading that is shown counts here, also a second one by the same man.
        listed = {g["cls"] for g in r["grades"] if g["kind"] == "scholar" and g["cls"]}
        if len({"ok" if c in ACCEPTED else "part" if c == "partial" else "weak" for c in listed}) > 1:
            tier, same = 3, False
        r.update(tier=tier, basis="scholars", agree=int(same and len(listed) == 1))
        return
    own = next((g for g in r["grades"] if g["kind"] == "compiler" and g["cls"]), None)
    if own:
        tier, _, _ = combine([own["cls"]])
        r.update(tier=tier, basis="compiler", agree=1)
        return
    r.update(tier=6, basis="none", agree=1)


# The anthologist himself says the narration is in al-Bukhari or Muslim.
SCHEMA = """
CREATE TABLE collections(id TEXT PRIMARY KEY, sort INT, name_en TEXT, name_ar TEXT, author_en TEXT, author_ar TEXT,
  died_ah INT, kind TEXT, kg_book INT, n INT, n_en INT);
CREATE TABLE books(coll TEXT, book_no INT, name_en TEXT, name_ar TEXT, n INT, first_id INT, PRIMARY KEY(coll, book_no));
CREATE TABLE hadith(id INTEGER PRIMARY KEY, coll TEXT NOT NULL, num TEXT, slug TEXT NOT NULL UNIQUE, label TEXT NOT NULL,
  book_no INT, chapter_en TEXT, chapter_ar TEXT, narrator TEXT, text_en TEXT, text_ar TEXT, note_en TEXT,
  tier INT NOT NULL, basis TEXT NOT NULL, agree INT NOT NULL, flags TEXT,
  kg_id INT, kg_score REAL, group_id INT, type_no INT, source_id INT, source_score REAL, url TEXT);
CREATE TABLE grades(hadith_id INT NOT NULL, grader TEXT NOT NULL, label TEXT NOT NULL, label_ar TEXT, cls TEXT, kind TEXT NOT NULL, edition TEXT);
CREATE TABLE chains(hadith_id INT NOT NULL, sanad_id INT NOT NULL, shared INT NOT NULL, place INT NOT NULL, PRIMARY KEY(hadith_id, sanad_id)) WITHOUT ROWID;
CREATE TABLE inferred(hadith_id INTEGER PRIMARY KEY, path TEXT NOT NULL);
CREATE TABLE verdicts(kg_id INT NOT NULL, grader TEXT NOT NULL, label_ar TEXT NOT NULL, cls TEXT, edition TEXT);
CREATE TABLE meta(key TEXT PRIMARY KEY, value TEXT);
"""


def sunnah_url(cid: str, r: dict) -> str | None:
    if cid == "muslim" and r["book_no"] == 0:
        return "https://sunnah.com/muslim/introduction"
    if cid == "malik":
        return f"https://sunnah.com/malik/{r['num']}" if r["num"] else None
    return f"https://sunnah.com/{cid}:{r['num']}" if r["num"] else None


def main() -> None:
    t0 = time.time()
    BUILD.mkdir(parents=True, exist_ok=True)
    primary: dict[str, list[dict]] = {}
    with Pool(8) as pool:
        for cid, rows, stats, nch, amb, dt in pool.imap_unordered(build_primary, PRIMARY):
            primary[cid] = rows
            n = len(rows)
            print(f"{cid:9s} n={n:5d} chain record={sum(r['kg'] is not None for r in rows)/n:6.1%} with chain={sum(bool(r['sanads']) for r in rows)/n:6.1%} "
                  f"chapter={nch/n:5.0%} graded={sum(bool(r['grades']) for r in rows)/n:5.0%} unclear chain split={amb} {stats} {dt}s", flush=True)
    primary = {c[0]: primary[c[0]] for c in PRIMARY}  # not the order they finished in: ties must fall the same way every time
    V = json.loads((BUILD / "verdicts.json").read_text(encoding="utf-8"))
    for key, items in V["core"].items():  # verdicts from the printed editions
        assert V["rows"][key] == fingerprint(primary[key]), f"verdicts.json was made for other {key} rows: run pipeline.primary again"
        for i, grader, v, _, n, sc in items:
            r = primary[key][i]
            if not any(g["grader"] == grader for g in r["grades"]):
                cls = classify_ruling(v)
                r["grades"].append({"grader": grader, "label": in_english(v, cls), "ar": v, "cls": cls, "kind": "scholar", "edition": V["editions"][key]})
    for cid, rows in primary.items():
        for r in rows:
            r["coll"] = cid
    sel = {c[0]: load_rows(c) for c in SELECTIONS}
    own_print = {cid: printed_rulings(cid, fingerprint(rows)) for cid, rows in sel.items()}
    print("anthology entries tied to their source (pass 1, pass 2, total):", link_selections(primary, sel))
    print("rulings on narrations that al-Bukhari left hanging:", graded_where_quoted(sel, own_print))
    at = lambda cid, num: next(i for i, r in enumerate(sel[cid]) if r["num"] == num)  # noqa: E731
    for (cid, num), (other, there) in GRADED_IN.items():
        own_print[cid][at(cid, num)] = [{**g, "edition": f"{g['edition']}, no. {there}"} for g in own_print[other][at(other, there)]]

    final, db = BUILD / "core.db", BUILD / "core.new.db"  # swapped in only when complete
    db.unlink(missing_ok=True)
    con = sqlite3.connect(db)
    con.executescript(SCHEMA)
    hid = 0
    for sort, c in enumerate(COLLECTIONS):
        cid, name = c[0], c[2]
        rows = primary.get(cid) or sel[cid]
        seen: Counter = Counter()
        for pos, r in enumerate(rows):
            hid += 1
            r["id"] = hid
            # A few rows are only a chapter title ("Bab ..."). They keep their number,
            # so that the vectors on disk stay in step, but they are not narrations.
            r["title_only"] = not r["en"] and ar_norm(r["ar"]).startswith("باب ") and len(r["ar"].split()) < 14
            if r["title_only"]:
                continue
            base = f"intro-{r['num']}" if cid == "muslim" and r["book_no"] == 0 else ((r["num"] or "").replace("/", "-") or f"n{pos + 1}")
            seen[base] += 1
            slug = f"{cid}:{base}" + (f"~{seen[base]}" if seen[base] > 1 else "")
            if base.startswith("intro-"):
                label = f"{name}, Introduction {r['num']}"
            elif r["num"] and "/" in r["num"]:
                label = "{}, Book {}, Hadith {}".format(name, *r["num"].split("/"))
            else:
                label = f"{name} {r['num']}" if r["num"] else f"{name}, entry {pos + 1}"
            if cid in primary:
                assign_tier(cid, r)
            else:
                src = r["source"]
                r["from_coll"] = src["coll"] if src is not None else cid
                r.update(grades=own_print[cid].get(pos, []), sanads=[], flags=[], agree=1)
                if src is not None:
                    r.update(kg=src["kg"], group=src.get("group"), type_no=src.get("type_no"))
                doubted = any(g["cls"] in WEAK | {"partial"} for g in r["grades"])
                if src is not None and src["basis"] == "consensus" and not (doubted and re.search(r"منقطع|معلقا|مرسلا?\b", ar_norm(r["ar"])[-160:])):
                    r.update(tier=1, basis="source", agree=int(not doubted))  # an editor who disputes it is named on the page
                elif cites_a_sahih(r["en"], r["ar"]) and not doubted:
                    r.update(tier=1, basis="attributed")
                elif any(g["cls"] for g in r["grades"]):  # graded in the anthology itself, and often in its source too
                    r["grades"] += [g for g in (src or {}).get("grades", []) if g["kind"] == "scholar" and g["cls"]]
                    assign_tier(cid, r)
                elif src is not None:
                    r.update(tier=src["tier"], basis="source", agree=src["agree"])
                else:
                    r.update(tier=6, basis="none")
            if chain_note(r["en"], r["narrator"]):
                r["flags"].append("chain")
            src = r.get("source")
            con.execute(
                "INSERT INTO hadith VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (hid, cid, r["num"], slug, label, r["book_no"], r.get("chap_en"), r.get("chap_ar"), r["narrator"], r["en"], r["ar"], r["note_en"],
                 r["tier"], r["basis"], r["agree"], ",".join(r["flags"]) or None, r.get("kg"), r.get("kg_score"), r.get("group"), r.get("type_no"),
                 src["id"] if src else None, r.get("source_score"), sunnah_url(cid, r)),
            )
            for g in r["grades"]:
                con.execute("INSERT INTO grades VALUES(?,?,?,?,?,?,?)", (hid, g["grader"], g["label"], g.get("ar"), g["cls"], g["kind"], g.get("edition")))
            if r.get("path"):
                con.execute("INSERT INTO inferred VALUES(?,?)", (hid, json.dumps(r["path"])))
            for s, place in r["sanads"]:
                con.execute("INSERT OR IGNORE INTO chains VALUES(?,?,?,?)", (hid, s, r.get("shared", 0), place))
        rows = [r for r in rows if not r["title_only"]]
        books: dict = {}
        for r in rows:
            b = books.setdefault(r["book_no"], [r["book_en"], r["book_ar"], 0, r["id"]])
            b[2] += 1
        con.executemany("INSERT INTO books VALUES(?,?,?,?,?,?)", [(cid, k, *v) for k, v in books.items()])
        con.execute("INSERT INTO collections VALUES(?,?,?,?,?,?,?,?,?,?,?)", (cid, sort, *c[2:7], c[7], c[8], len(rows), sum(bool(r["en"]) for r in rows)))
    for key, items in V["library"].items():
        con.executemany("INSERT INTO verdicts VALUES(?,?,?,?,?)", [(k, g, v, classify_ruling(v), V["editions"][key]) for k, g, v, *_ in items])
    texts = hashlib.sha1()
    for row in con.execute("SELECT id, slug, narrator, text_en, text_ar FROM hadith ORDER BY id"):
        texts.update(repr(row).encode())
    con.executemany("INSERT INTO meta VALUES(?,?)", [("texts", texts.hexdigest()), ("built", time.strftime("%Y-%m-%d"))])
    con.executescript(
        "CREATE INDEX h_group ON hadith(group_id); CREATE INDEX h_kg ON hadith(kg_id); CREATE INDEX h_book ON hadith(coll, book_no, id);"
        "CREATE INDEX h_source ON hadith(source_id); CREATE INDEX g_h ON grades(hadith_id); CREATE INDEX v_kg ON verdicts(kg_id); ANALYZE;"
    )
    con.commit()
    print("\ncollection    n      1 sahih 2 hasan 3 differ 4 da'if 5 v.weak 6 none")
    for cid, *_ in COLLECTIONS:
        t = dict(con.execute("SELECT tier, count(*) FROM hadith WHERE coll=? GROUP BY 1", (cid,)).fetchall())
        print(f"{cid:15s}{sum(t.values()):6d}  " + " ".join(f"{t.get(k, 0):7d}" for k in range(1, 7)))
    print("total", con.execute("SELECT count(*) FROM hadith").fetchone()[0], f"in {time.time()-t0:.0f}s")
    con.close()
    try:
        os.replace(db, final)
    except PermissionError:  # Windows keeps a file that is in use
        sys.exit(f"Built {db.name}, but {final.name} is in use. Stop the site and run this again, or rename the file yourself.")


if __name__ == "__main__":
    main()
