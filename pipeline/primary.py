"""Verdicts read from the graded print editions themselves (OpenITI texts).

Every verdict is tied to the narration it was printed under by comparing the
narration's text, never by number, because editions number differently.
Output: data/build/verdicts.json with verdicts keyed by library record and by
(collection, position) for the English collections.
"""

from __future__ import annotations

import json
import re
import sqlite3
import time
from multiprocessing import Pool
from pathlib import Path

from app.verdicts import classify_ruling
from pipeline.align import align, shingles

ROOT = Path(__file__).resolve().parent.parent
RAW = ROOT / "data" / "raw"
KG = RAW / "hadith-kg" / "hadith-kg.db"
MIN_CONTAIN = 0.72

NOISE = re.compile(r"PageV\w+P\w+|\bms\d+\b|<[^>]*>|§|-\[\d+\]-|\[ص: \d+\]")


def body(name: str) -> str:
    t = (RAW / "openiti" / f"{name}.txt").read_text(encoding="utf-8")
    t = t[t.index("#META#Header#End#") :]
    return re.sub(r"\r?\n~~", " ", t)


def clean(s: str) -> str:
    s = NOISE.sub(" ", s)
    s = re.sub(r"(?m)^#+\s*\|*\s?", "", s)
    return re.sub(r"\s+", " ", s).strip()


def whole(v: str, most: int = 900) -> str:
    """A ruling as printed; where a very long one is shortened, that is shown."""
    v = v.strip(" #")
    return v if len(v) <= most else v[:most].rsplit(" ", 1)[0] + " …"


def increasing(matches):
    """Keep only numbers that continue the edition's own count."""
    last, out = 0, []
    for m in matches:
        n = int(m.group(1))
        if last < n <= last + 60:
            out.append((n, m))
            last = n
    return out


def numbered_blocks(t: str, pat: str):
    ms = increasing(re.finditer(pat, t))
    for i, (n, m) in enumerate(ms):
        end = ms[i + 1][1].start() if i + 1 < len(ms) else min(len(t), m.end() + 6000)
        yield n, t[m.end() : end]


def marked(name: str, marker: str, grader: str):
    """Editions that print '[marker]' followed by the verdict line."""
    for n, blk in numbered_blocks(body(name), r"\n### \|+ (\d+) ?- ?[^\n]*\n"):
        parts = re.split(r"\n### \|+ " + marker + r"\s*:?\s*\n", blk)
        text = clean(re.split(r"\n### \|+ (?!\[ص)", parts[0])[0])
        out = []
        for p in parts[1:2]:
            v = clean(p.split("\n### ")[0].split("\n# ")[0].lstrip("# "))
            v = re.sub(r"^\d+ ?- ?", "", v)
            if v:
                out.append((grader, whole(v)))
        yield n, text, out


def khuzayma():
    who = {"الأعظمي": "Muhammad Mustafa al-A'zami", "الألباني": "Al-Albani"}
    for n, blk in numbered_blocks(body("khuzayma_1446"), r"\n### \|+ (\d+) ?- ?[^\n]*\n"):
        parts = re.split(r"\n### \|+ \[التعليق\]\s*\n", blk)
        text = clean(re.split(r"\n### \|+ (?!\[ص)", parts[0])[0])
        out = []
        for p in parts[1:]:
            for m in re.finditer(r"قال (الأعظمي|الألباني)\s*:\s*([^\n]+)", p.split("\n### ")[0]):
                out.append((who[m.group(1)], whole(clean(m.group(2)))))
        yield n, text, out


_NEXT_ONE = re.compile(r"\s\d{1,4}\s*-\s*(?:أخبرن[اي]|حدثن[اي]|سمعت|وأخبرنا|وحدثنا)")
_DIGITIZER = re.compile(r"\[?\s*تنبيه(?: آخر)?\s*!*\s*\]?|-?\s*مدخل بيانات الشاملة\s*-?\.?")
_HE_SAID = re.compile(r"[^.]*الشيخ(?: شعيب)?[^.\u00ab]{0,90}?(?:فقال|قال)\s*:?\s*\u00ab([^\u00bb]+)\u00bb\.?")


def his_words(s: str) -> str:
    """Without the next hadith, which sometimes follows on the same line, and without
    the remarks of those who digitized the edition ("then the shaykh said: '...'")."""
    s = _NEXT_ONE.split(clean(s), maxsplit=1)[0]
    return whole(clean(_HE_SAID.sub(r" \1. ", _DIGITIZER.sub(" ", s))))


def hibban():
    t = body("hibban_1734")
    for n, blk in numbered_blocks(t, r"#\s*(\d+)\s*(?:ms\d+\s*)?- "):
        text, _, rest = blk.partition("__________L")
        out = []
        if rest:
            alb, _, arn = rest.partition("\n# S")
            two_parts = "تنبيه" in alb[:24]  # a note by the digitizers in place of his ruling
            alb, arn = his_words(alb.split("\n### ")[0]), his_words(re.split(r"\n### |\n# __________", arn)[0])
            if alb and not two_parts:
                out.append(("Al-Albani", alb))
            if arn:
                out.append(("Shu'ayb al-Arna'ut", arn))
        yield n, clean(text), out


def musnad():
    g = json.loads((RAW / "itqan" / "ahmed" / "arnaut_grades.json").read_text(encoding="utf-8"))
    for n, blk in numbered_blocks(body("musnad_25794"), r"\n#\s*\*?\s*(\d+)\s*(?:ms\d+\s*)?- "):
        v = g.get(str(n), {}).get("raw", "").strip()
        yield n, clean(re.sub(r"\(\d+\)|\. \. \.[ .]*", " ", blk.split("\n### ")[0])), [("Shu'ayb al-Arna'ut", v)] if v else []


def apart(rows: list[list], printed: dict[int, str], record: dict[int, str]) -> list[list]:
    """Some books repeat a text word for word under another chain, with another ruling.
    When two printed rulings of one scholar land on one record, the one belongs to it
    that was printed under the same chain: the whole wording is compared, names included."""
    by: dict[tuple, list[list]] = {}
    for r in rows:
        by.setdefault((r[0], r[1]), []).append(r)

    def close(r: list) -> tuple:
        a, b = shingles(printed[r[4]]), shingles(record[r[0]])
        return len(a & b) / max(1, len(a | b)), -r[4]

    return [max(rs, key=close) if len(rs) > 1 else rs[0] for rs in by.values()]


SOURCES = {
    # key: (library book id, parser, printed edition)
    "ahmad": (9, musnad, "Musnad Ahmad, ed. Shu'ayb al-Arna'ut et al., Mu'assasat al-Risala, 1421 AH"),
    "hibban": (11, hibban, "Sahih Ibn Hibban, ed. Shu'ayb al-Arna'ut, Mu'assasat al-Risala, 1414 AH, with al-Albani's comments"),
    "hakim": (12, lambda: marked("hakim_2266", r"\[التعليق - من تلخيص الذهبي\]", "Al-Dhahabi"), "Al-Mustadrak with al-Dhahabi's Talkhis, Dar al-Kutub al-'Ilmiyya"),
    "abuyala": (37, lambda: marked("abuyala_12520", r"\[حكم حسين سليم أسد\]", "Husayn Salim Asad"), "Musnad Abi Ya'la, ed. Husayn Salim Asad, Dar al-Ma'mun"),
    "darimi": (7, lambda: marked("darimi_21795", r"\[تعليق المحقق\]", "Husayn Salim Asad"), "Sunan al-Darimi, ed. Husayn Salim Asad al-Darani, Dar al-Mughni"),
    "khuzayma": (10, khuzayma, "Sahih Ibn Khuzayma, ed. M. M. al-A'zami, al-Maktab al-Islami"),
    "adab": (335, lambda: marked("adab_12991", r"\[قال الشيخ الألباني\]", "Al-Albani"), "Al-Adab al-Mufrad with al-Albani's verdicts"),
}
CORE = {"ahmad", "darimi", "adab"}  # also in English


def run(key: str):
    t0 = time.time()
    book, parse, edition = SOURCES[key]
    items = [x for x in parse() if x[1]]
    texts = [x[1] for x in items]
    con = sqlite3.connect(f"file:{KG.as_posix()}?mode=ro", uri=True)
    lib = con.execute("SELECT id, nass FROM hadiths WHERE book_id=? ORDER BY no_inbook, id", (book,)).fetchall()

    def attach(matches, target_ids):
        rows, used = [], set()
        for (n, _, vs), m in zip(items, matches):
            if not m or max(m["ca"], m["cb"]) < MIN_CONTAIN:
                continue
            for grader, v in vs:
                rows.append([target_ids[m["j"]], grader, v, classify_ruling(v), n, round(max(m["ca"], m["cb"]), 3)])
                used.add(target_ids[m["j"]])
        return apart(rows, {n: t for n, t, _ in items}, dict(lib)), used

    rows, used = attach(align(texts, [r[1] for r in lib]), [r[0] for r in lib])
    core_rows, rows_are = [], None
    if key in CORE:
        from pipeline.build_core import COLLECTIONS, fingerprint, load_rows  # the same rows in the same order as the build

        ours = load_rows(next(c for c in COLLECTIONS if c[0] == key))
        rows_are = fingerprint(ours)
        for i, m in enumerate(align([r["ar"] for r in ours], texts)):
            if m and max(m["ca"], m["cb"]) >= MIN_CONTAIN:
                n, _, vs = items[m["j"]]
                core_rows += [[i, g, v, classify_ruling(v), n, round(max(m["ca"], m["cb"]), 3)] for g, v in vs]
    return key, edition, len(items), sum(1 for x in items if x[2]), len(lib), rows, len(used), core_rows, rows_are, round(time.time() - t0, 1)


def main():
    out = {"library": {}, "core": {}, "editions": {}, "rows": {}}
    with Pool(7) as pool:
        for key, ed, n, nv, nl, rows, used, core, rows_are, dt in pool.imap_unordered(run, list(SOURCES)):
            out["library"][key], out["editions"][key] = rows, ed
            if core:
                out["core"][key], out["rows"][key] = core, rows_are
            unclassified = sum(1 for r in rows if r[3] is None)
            print(f"{key:9s} printed={n:6d} with verdict={nv:6d} | library records={nl:6d} graded={used:6d} ({used/nl:.0%}) verdicts={len(rows)} no-class={unclassified} | english rows={len(core)} {dt}s", flush=True)
    (ROOT / "data" / "build" / "verdicts.json").write_text(json.dumps(out, ensure_ascii=False), encoding="utf-8")


if __name__ == "__main__":
    main()
