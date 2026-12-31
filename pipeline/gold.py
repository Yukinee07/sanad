"""The hand-labelled questions, resolved to this build's narrations.

queries.jsonl was written first. Its even-numbered questions were for tuning and the
odd-numbered ones were held back; those were asked once (56 questions: the wanted
narration in the first three for 80%), and what they showed was then put right, so
they no longer measure anything. The tuning questions also exist in other languages
(other_languages.jsonl), with the same right answers.

fresh.jsonl was written after that by someone who had seen neither the code nor the
lists, from the texts alone: long, personal questions full of slang. It was asked once
as well (80 questions: 46% in the first three), and then used to fit the weights for
long questions. For the next honest number, somebody has to write new questions.
"""

from __future__ import annotations

import json
from pathlib import Path

from app import store
from app.detail import alike

FILE = Path(__file__).resolve().parent.parent / "tests" / "gold" / "queries.jsonl"
TRANSLATED = FILE.with_name("other_languages.jsonl")
EXTRA = FILE.with_name("extra.jsonl")  # questions that once went wrong, kept for tuning
FRESH = FILE.with_name("fresh.jsonl")


def questions(fresh: bool = False) -> list[dict]:
    """Everything that was labelled, the translated tuning questions included. The
    second blind set stands apart."""
    if fresh:
        return [json.loads(line) for line in FRESH.read_text(encoding="utf-8").splitlines() if line.strip()]
    qs = [json.loads(line) for line in FILE.read_text(encoding="utf-8").splitlines()]
    by_id = {q["id"]: q for q in qs}
    none = {"kind": "none", "relevant": [], "key": [], "topic": "", "note": ""}
    for line in TRANSLATED.read_text(encoding="utf-8").splitlines():
        t = json.loads(line)
        qs.append({**(by_id[t["of"]] if t["of"] else none), **t, "translated": True})
    return qs + [json.loads(line) for line in EXTRA.read_text(encoding="utf-8").splitlines()]


def load(split: str | None = None) -> list[dict]:
    """`relevant` and `key` become sets of entry ids, with every copy of the same
    narration included. `sets` keeps them apart, one set for each labelled hadith."""
    c = store.db()
    twins: dict[int, frozenset[int]] = {}
    out = []
    fresh = split == "fresh"
    for q in questions(fresh):
        dev = q.get("translated", False) or q["id"][0] == "x" or int(q["id"][1:]) % 2 == 0
        if split and not fresh and (split == "dev") != dev:
            continue
        got: dict = {}
        for k in ("relevant", "key"):
            sets = []
            for ref in q[k]:
                r = c.execute("SELECT id, source_id FROM hadith WHERE slug=?", (ref,)).fetchone()
                if r is None:
                    continue
                i = r["source_id"] or r["id"]
                if i not in twins:
                    kg = c.execute("SELECT kg_id FROM hadith WHERE id=?", (i,)).fetchone()[0]
                    near = alike(kg)
                    ids = [x[0] for x in c.execute(f"SELECT id FROM hadith WHERE +source_id IS NULL AND kg_id IN ({','.join('?' * len(near))})", tuple(near))] if near else []
                    twins[i] = frozenset([i, *ids])
                sets.append(twins[i])
            got[k] = set().union(*sets) if sets else set()
            got[k + "_sets"] = sets
        out.append({**q, **got, "dev": dev})
    return out


def chosen(split: str) -> list[dict]:
    """Questions in Urdu, Malay and Manglish, asked with that language chosen. `split`: "tune",
    which the Urdu weights and the Malay word list were made with, or "held", asked once at the end."""
    labelled = {q["id"]: q for q in [*load(), *load("fresh")]}
    out = []
    for name in ("urdu", "malay"):
        for line in FILE.with_name(f"{name}.jsonl").read_text(encoding="utf-8").splitlines():
            q = json.loads(line)
            if q["set"] == split:
                out.append({**labelled[q["of"]], **q, "tongue": "ur" if name == "urdu" else "ms"})
    return out
