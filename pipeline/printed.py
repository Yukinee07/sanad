"""Rulings read from the scholars' own printed editions of the Sunan and the anthologies.

The English labels that circulate in open datasets were made from these texts by
machine and lost much on the way: "sahih, see al-Da'ifa 2302" became "Da'if"
because the title of a book was taken for the ruling, and "sahih except for ..."
became one or the other. Here the printed Arabic is read again. Each ruling keeps
its Arabic words and is tied to our entry by comparing the narration's text.

Output: data/build/printed.json, {collection: [[position, grader, words, class, edition, score], ...]}
"""

from __future__ import annotations

import gzip
import json
import re
import sqlite3
import sys
import time
from collections import Counter
from multiprocessing import Pool
from pathlib import Path

from app.text import ar_norm
from app.verdicts import ACCEPTED, WEAK, classify_ruling, in_english
from pipeline.align import align

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "data" / "raw" / "shamela"
OUT = ROOT / "data" / "build" / "printed.json"
MIN_CONTAIN = 0.72

DIGITS = str.maketrans("٠١٢٣٤٥٦٧٨٩", "0123456789")
RULE = "_________"
# How a ruling can open. Anything else in a footnote is about words or manuscripts.
OPENS = re.compile(
    r"(?:و?هذا |و?هو |مرفوع |رجال |في )?(?:حديث|الحديث|خبر|اثر|متن|متنه|هذا|هذا حديث|اسناد|اسناده|اسناداه|اسانيده|سنده|رجاله|مرفوعه|المرفوع منه|الموقوف منه)?\s*"
    r"(?:صحيح|حسن|ضعيف|منكر|شاذ|موضوع|باطل|قوي|جيد|اسناده|سنده|رجاله|مرسل|منقطع|معضل|مقطوع|موقوف|متفق|متواتر|لا يصح|ليس بصحيح|لا اصل|كذب|واه|لا باس)"
)


def pages(book: int) -> list[str]:
    path = SRC / f"{book}.db"
    if not path.exists():
        path.write_bytes(gzip.open(SRC / f"{book}.db.gz").read())
    con = sqlite3.connect(f"file:{path.as_posix()}?mode=ro", uri=True)
    return [(r[0] or "").translate(DIGITS).replace("\r", "") for r in con.execute("SELECT content FROM page ORDER BY id")]


def flat(s: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"⦗\d+⦘|\[ص: ?\d+\]|\(\^?\d+\)|﵀|﵁|﵂|﵃|﵄|﵇", " ", s)).strip()


def is_ruling(s: str) -> bool:
    """A note that opens with a title in quotation marks ("Husn al-Muhadara",
    "Sahih Muslim") cites a book; it is not a verdict of hasan or sahih."""
    return not re.match(r"\s*(?:في |انظر |أي في )?[\"«“(]", s) and bool(OPENS.match(ar_norm(s)[:80]))


def runs_on(last: int, n: int) -> bool:
    """Does this number continue the edition's own count?"""
    return last < n <= last + 60


def last_line(book: int, grader: str):
    """One hadith to a page; al-Albani's ruling is the last line under it."""
    last = 0
    for t in pages(book):
        m = re.match(r"\s*(\d+)\s*(?:م\s*)?-\s*", t)
        if not m or not (runs_on(last, int(m.group(1))) or int(m.group(1)) == last):
            continue
        last = int(m.group(1))
        text, _, notes = t[m.end() :].partition(RULE)
        lines = [x.strip(" .\t") for x in re.sub(r"\[ش[^\]]*\]?", " ", notes).split("\n") if x.strip(" .\t")]
        said = next((x for x in reversed(lines) if len(x) < 220 and is_ruling(x)), None)
        yield last, flat(text), [(grader, flat(said))] if said else []


def in_brackets(book: int, grader: str, number: str):
    """Al-Albani's Sahih and Da'if Sunan al-Nasa'i: "(sahih) - Ibn Majah 855" follows
    the text, sometimes with words after the bracket: "(sahih), but his words ..."."""
    t = "\n".join(re.sub(r"\s*\(\^\d+\)", "", p.partition(RULE)[0]) for p in pages(book))
    marks, last = [], 0
    for m in re.finditer(number, t):
        n = int(m.group(1))
        if runs_on(last, n):
            marks.append((n, m))
            last = n
    for i, (n, m) in enumerate(marks):
        blk = t[m.end() : marks[i + 1][1].start() if i + 1 < len(marks) else m.end() + 4000]
        found = [x for x in re.finditer(r"\n\s*[(\[]((?:[^()\[\]\n]|\([^()\n]*\))*)[)\]]([^\n]*)", blk) if is_ruling(x.group(1))]
        said = None
        if found:
            inside, after = found[-1].group(1), found[-1].group(2)
            after = re.split(r"\s*[-:]\s", " " + after)[0]  # what stands after a dash or colon are references
            said = flat(re.split(r"\s-\s|\s-(?=\S)", inside)[0] + (" " + after if re.search("لكن|دون|إلا|قوله", after) else "")).strip(" .،")
        yield n, flat(blk[: found[-1].start()] if found else blk), [(grader, said)] if said else []


def in_title(book: int, grader: str, number: str):
    """The ruling stands in brackets after the number, before the text."""
    for t in pages(book):
        m = re.match(number, t)
        if m:
            said = flat(m.group(2))
            yield int(m.group(1)), flat(t[m.end() :].partition(RULE)[0]), [(grader, said)] if is_ruling(said) else []


def in_notes(book: int, grader: str, number: str = r"(?m)^\s*(?:\d+/)?(\d+)\s*(?:م\s*)?-\s+"):
    """Editions with numbered footnotes, several hadith to a page: the first note
    on a hadith that opens with a ruling is the editor's ruling on it."""
    last, n, text, marks = 0, None, "", []
    notes: dict[tuple[int, str], str] = {}

    def done():
        found = next((notes[k] for k in marks if k in notes and is_ruling(re.sub(r"^\s*-\s*", "", notes[k]))), None)
        return n, flat(text), [(grader, flat(re.sub(r"^\s*-\s*", "", found))[:400])] if found else []

    for pid, t in enumerate(pages(book)):
        main, _, foot = t.partition(RULE)
        parts = re.split(r"(?m)^\s*\(\^?(\d+)\)\s*", "\n" + foot)
        for k in range(1, len(parts) - 1, 2):
            notes[(pid, parts[k])] = parts[k + 1].strip()
        at = 0
        for m in re.finditer(number, main):
            if not runs_on(last, int(m.group(1))):
                continue
            piece = main[at : m.start()]
            if n is not None:
                text += "\n" + piece
                marks += [(pid, x) for x in re.findall(r"\(\^?(\d+)\)", piece)]
                yield done()
            n, last, text, marks, at = int(m.group(1)), int(m.group(1)), "", [], m.end()
        piece = main[at:]
        text += "\n" + piece
        marks += [(pid, x) for x in re.findall(r"\(\^?(\d+)\)", piece)]
    if n is not None:
        yield done()


def own_book(name: str, grader: str):
    """Al-Albani's Sahih and Da'if Sunan al-Tirmidhi, in the OpenITI corpus."""
    t = (ROOT / "data" / "raw" / "openiti" / f"{name}.txt").read_text(encoding="utf-8")
    t = re.sub(r"\r?\n~~", " ", t[t.index("#META#Header#End#") :])
    for blk in re.split(r"\n# \(سنن الترمذي\)\s*\n", t)[1:]:
        m = re.match(r"#?\s*(\d+)\s*(?:ms\d+)?\s*(.*?)\n# تحقيق الألباني\s*:?\s*\n?#?\s*(.*?)(?:\n# PageV|\Z)", blk, re.S)
        if m:
            said = re.sub(r"\s+", " ", re.sub(r"ms\d+|PageV\w+|//[^/]*//", " ", m.group(3))).strip(" #،,")
            # "sahih, Ibn Majah (1379)": what follows the ruling is where else he discusses it
            said = re.split(
                r"\s*[،,]\s*(?=(?:ابن|صحيح|ضعيف|حسن)?\s*(?:أبي|ابن|ماجة|سنن)\b)|\s*[،,]?\s*(?=(?:الإرواء|إرواء|المشكاة|الصحيحة|الضعيفة|الروض|التعليق|تخريج|مختصر|صفة|غاية|الجامع|فقه السيرة|دفاع عن|نقد |الظلال|آداب الزفاف|أحاديث البيوع|أحكام الجنائز)(?:\s|$|[،,]))", said
            )[0]
            yield int(m.group(1)), flat(m.group(2)), [(grader, said[:300])] if is_ruling(said) else []


ALBANI, ARNAUT = "Al-Albani", "Shu'ayb al-Arna'ut"
ZUHAYRI, FAHL = "Samir al-Zuhayri", "Maher Yasin al-Fahl"
EDITIONS = {
    # key: (collection, reader, printed edition)
    "abudawud-albani": ("abudawud", lambda: last_line(1726, ALBANI), "Sunan Abi Dawud, ed. M. M. 'Abd al-Hamid, with al-Albani's rulings"),
    "tirmidhi-albani-book": ("tirmidhi", lambda: own_book("albani_tirmidhi", ALBANI), "Al-Albani, Sahih wa Da'if Sunan al-Tirmidhi"),
    "tirmidhi-albani": ("tirmidhi", lambda: last_line(1435, ALBANI), "Sunan al-Tirmidhi, ed. Ahmad Shakir et al., with al-Albani's rulings"),
    "ibnmajah-albani": ("ibnmajah", lambda: last_line(1198, ALBANI), "Sunan Ibn Majah, ed. M. F. 'Abd al-Baqi, with al-Albani's rulings"),
    "nasai-albani-sahih": ("nasai", lambda: in_brackets(1147, ALBANI, r"(?m)^\s*(\d+)\s*-\s+(?!\()"), "Al-Albani, Sahih Sunan al-Nasa'i"),
    "nasai-albani-daif": ("nasai", lambda: in_brackets(1148, ALBANI, r"(?m)^\s*(\d+)\s*-\s*\d+\s+"), "Al-Albani, Da'if Sunan al-Nasa'i"),
    "abudawud-arnaut": ("abudawud", lambda: in_notes(117359, ARNAUT), "Sunan Abi Dawud, ed. Shu'ayb al-Arna'ut, al-Risala"),
    "tirmidhi-arnaut": ("tirmidhi", lambda: in_notes(1363, ARNAUT), "Sunan al-Tirmidhi, ed. Shu'ayb al-Arna'ut et al., al-Risala"),
    "nasai-arnaut": ("nasai", lambda: in_notes(1339, ARNAUT), "Sunan al-Nasa'i, ed. under Shu'ayb al-Arna'ut, al-Risala"),
    "ibnmajah-arnaut": ("ibnmajah", lambda: in_notes(98138, ARNAUT), "Sunan Ibn Majah, ed. Shu'ayb al-Arna'ut et al., al-Risala"),
    "mishkat-albani": ("mishkat", lambda: in_title(8360, ALBANI, r"\s*(\d+)\s*-?\s*(?:\[\d+\])?\s*\(([^)]*)\)"), "Mishkat al-Masabih, ed. al-Albani"),
    "shamail-albani": ("shamail", lambda: in_title(700, ALBANI, r"\s*(\d+)\s*-\s*\(([^)]*)\)"), "Al-Albani, Mukhtasar al-Shama'il"),
    "bulugh-zuhayri": ("bulugh", lambda: in_notes(9111, ZUHAYRI), "Bulugh al-Maram, ed. Samir al-Zuhayri"),
    "bulugh-fahl": ("bulugh", lambda: in_notes(17757, FAHL), "Bulugh al-Maram, ed. Maher al-Fahl"),
    "riyad-albani": ("riyadussalihin", lambda: in_title(512, ALBANI, r"\s*(\d+)\s*-\s*\(([^)]*)\)"), "Riyad al-Salihin, al-Albani's notes"),
}


def run(key: str):
    from pipeline.build_core import COLLECTIONS, fingerprint, load_rows

    t0 = time.time()
    cid, read, edition = EDITIONS[key]
    items = [x for x in read() if len(x[1]) > 12]
    theirs = load_rows(next(c for c in COLLECTIONS if c[0] == cid))
    ours = [r["ar"] for r in theirs]
    rows = []
    for i, m in enumerate(align(ours, [x[1] for x in items])):
        if m and max(m["ca"], m["cb"]) >= MIN_CONTAIN:
            n, _, said = items[m["j"]]
            for who, v in said:
                cls = classify_ruling(v)
                if cls or in_english(v, None):  # a note that merely mentions a "Sahih" is not a ruling
                    rows.append([i, who, v, cls, key, round(max(m["ca"], m["cb"]), 3), n])
    return key, cid, len(items), sum(bool(x[2]) for x in items), len(ours), rows, fingerprint(theirs), round(time.time() - t0, 1)


def settle(rows: list[list]) -> dict[int, dict[str, dict]]:
    """One ruling for each scholar on each entry. Where two of a scholar's books
    cover it, the one that names an exception is the fuller statement; where one
    accepts and the other rejects the same text, he accepted it only in part."""
    by: dict = {}
    for i, who, words, _, key, score, n in rows:
        cls = classify_ruling(words)  # read afresh, so that the class always follows the rules as they stand
        by.setdefault(i, {}).setdefault(who, []).append({"ar": words, "cls": cls, "key": key, "score": score, "no": n})
    out: dict = {}
    for i, people in by.items():
        for who, said in people.items():
            best = max(said, key=lambda x: (x["cls"] == "partial", x["cls"] is not None, x["score"] >= 0.85, -list(EDITIONS).index(x["key"])))
            sides = {"ok" if x["cls"] in ACCEPTED else "weak" for x in said if x["cls"] in ACCEPTED | WEAK and x["score"] >= 0.85}
            if len(sides) == 2 and all(x["key"].startswith("nasai") for x in said):
                best = {**best, "ar": " / ".join(x["ar"] for x in said), "cls": "partial"}
            out.setdefault(i, {})[who] = best
    return out


def main() -> None:
    out: dict = {"rulings": {}, "rows": {}, "editions": {k: v[2] for k, v in EDITIONS.items()}}
    want = sys.argv[1:] or list(EDITIONS)
    with Pool(8) as pool:
        for key, cid, n, nv, ours, rows, rows_are, dt in pool.imap_unordered(run, want):
            out["rulings"].setdefault(cid, []).extend(rows)
            out["rows"][cid] = rows_are
            got = len({r[0] for r in rows})
            print(f"{key:20s} printed {n:5d}, with a ruling {nv:5d} | our entries {ours:5d}, graded {got:5d} ({got/ours:.0%}) | {dict(Counter(r[3] for r in rows).most_common())} {dt}s", flush=True)
    for rows in out["rulings"].values():
        rows.sort(key=lambda r: (r[0], list(EDITIONS).index(r[4])))
    if want == list(EDITIONS):
        OUT.write_text(json.dumps(out, ensure_ascii=False), encoding="utf-8")


if __name__ == "__main__":
    main()
