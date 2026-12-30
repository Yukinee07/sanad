"""Compare our chains with a second, independently annotated dataset.

The two use unrelated numbering for narrators. Where both record one chain of
the same length for the same hadith, the people in it are paired by position.
If both identified the narrators correctly, each of ours should always meet the
same one of theirs. The pairing also supplies established English names.
"""

from __future__ import annotations

import csv
import json
import re
import sqlite3
from collections import Counter, defaultdict
from multiprocessing import Pool
from pathlib import Path

from pipeline.align import align

ROOT = Path(__file__).resolve().parent.parent
RAW, BUILD = ROOT / "data" / "raw", ROOT / "data" / "build"
KG = RAW / "hadith-kg" / "hadith-kg.db"
BOOKS = {"Sahih Bukhari": 1, "Sahih Muslim": 2, "Jami' al-Tirmidhi": 3, "Sunan Abi Da'ud": 4, "Sunan an-Nasa'i": 5, "Sunan Ibn Majah": 6}


def pairs(job):
    name, book, rows = job
    con = sqlite3.connect(f"file:{KG.as_posix()}?mode=ro", uri=True)
    lib = con.execute("SELECT id, nass FROM hadiths WHERE book_id=? ORDER BY no_inbook, id", (book,)).fetchall()
    out, compared = [], 0
    for (chain, _), m in zip(rows, align([r[1] for r in rows], [x[1] for x in lib])):
        if not m or max(m["ca"], m["cb"]) < 0.85:
            continue
        sanads = con.execute("SELECT id FROM sanads WHERE hadith_id=?", (lib[m["j"]][0],)).fetchall()
        theirs = [int(x) for x in re.findall(r"\d+", chain or "")]
        if len(sanads) != 1 or not theirs:
            continue
        ours = [r[0] for r in con.execute("SELECT rawi_id FROM sanad_rawis WHERE sanad_id=? ORDER BY pos", sanads[0])][1:]
        if len(ours) == len(theirs):
            compared += 1
            out += zip(ours, theirs)
    return name, compared, out


def main() -> None:
    csv.field_size_limit(10**8)
    rows = defaultdict(list)
    with open(RAW / "rawis" / "kaggle_hadiths_clean.csv", encoding="utf-8", newline="") as f:
        for r in csv.DictReader(f):
            rows[r["source"].strip()].append((r["chain_indx"], r["text_ar"]))
    votes: dict[int, Counter] = defaultdict(Counter)
    with Pool(6) as pool:
        for name, n, ps in pool.imap_unordered(pairs, [(k, b, rows[k]) for k, b in BOOKS.items()]):
            print(f"{name:20s} {n} chains of equal length compared", flush=True)
            for a, b in ps:
                votes[a][b] += 1
    total = sum(sum(c.values()) for c in votes.values())
    same = sum(c.most_common(1)[0][1] for c in votes.values())
    print(f"{total} narrator positions, {same / total:.2%} consistent, {len(votes)} narrators")
    (BUILD / "rawi_votes.json").write_text(json.dumps({str(k): v.most_common(4) for k, v in votes.items()}), encoding="utf-8")


if __name__ == "__main__":
    main()
