"""How far do plain methods get on the questions the search was first measured on?

BM25, each embedding model alone, and the three fused by reciprocal rank, on the 56 questions
held back from the first set and the 80 of the blind one. Copies of a narration count once,
with the site's own grouping. What the whole search reached on the same questions when they
were first asked is written in docs/METHODOLOGY.md. Loads the search engine (about 4 GB of
memory). Run: python -m tests.baselines"""

from __future__ import annotations

import numpy as np

from app.same import fold
from app.search import Engine
from app.text import ar_query_terms, en_index_text, is_arabic
from pipeline.gold import load

DEEP = 400


def main() -> None:
    e = Engine()

    def by_meaning(scores: np.ndarray) -> list[int]:
        return [int(e.doc_ids[k]) for k in np.argsort(-np.maximum.reduceat(scores, e.starts))[:DEEP]]

    def by_words(q: str) -> list[int]:
        ar = is_arabic(q)
        words = dict.fromkeys(ar_query_terms(q) if ar else en_index_text(q).split())
        found = e._words("ar_fts" if ar else "en_fts", " OR ".join(f'"{w}"' for w in words), DEEP) if words else {}
        return sorted(found, key=lambda i: -found[i])

    def fused(*lists: list[int]) -> list[int]:
        score: dict[int, float] = {}
        for one in lists:
            for r, i in enumerate(one):
                score[i] = score.get(i, 0) + 1 / (60 + r)
        return sorted(score, key=lambda i: (-score[i], i))

    def place(ids: list[int], wanted: set[int]) -> int:
        shown = [(1 - r * 1e-4, i) for r, i in enumerate(ids[:DEEP])]
        groups = list(fold(shown, lambda i: int(e.group[i]), lambda i: e.tell.get(i, frozenset()), lambda i: bool(e.has_en[i]), lambda i: bool(e.note[i]), lambda i: e.who.get(i, frozenset())))
        groups.sort(key=lambda g: -max(s for s, _ in g))
        return next((k for k, g in enumerate(groups, 1) if any(i in wanted for _, i in g)), 10**6)

    blind = [q for q in load("fresh") if q["key"]]
    sets = {
        "held back": [q for q in load("test") if q["key"] and q.get("lang", "en") == "en"],
        "blind": blind,
        "blind, English": [q for q in blind if q["lang"] == "en"],
        "blind, other languages": [q for q in blind if q["lang"] != "en"],
    }
    places: dict[str, dict[str, int]] = {}
    for q in {q["query"]: q for some in sets.values() for q in some}.values():
        text = q["query"]
        words, arctic, m3 = by_words(text), by_meaning(e.vec @ e.en.queries([text])[0]), by_meaning(e.vec_m @ e.multi.queries([text])[0])
        lists = {"BM25": words, "Arctic-Embed 2.0": arctic, "M3-Embedding": m3, "the three fused": fused(arctic, m3, words)}
        places[text] = {name: place(ids, q["key"]) for name, ids in lists.items()}
    for name, some in sets.items():
        print(f"\n{name}: {len(some)} questions")
        for method in next(iter(places.values())):
            at = [places[q["query"]][method] for q in some]
            print(f"   {method:18}" + "   ".join(f"first {n}: {sum(p <= n for p in at):2} ({np.mean([p <= n for p in at]):.1%})" for n in (1, 3, 10)))


if __name__ == "__main__":
    main()
