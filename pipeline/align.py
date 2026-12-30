"""Content alignment between two editions of the same hadith book.

Never trusts numbering. Each text becomes a set of word trigrams (isnad and
matn together, honorifics removed); candidates are ranked by how much of one
text is contained in the other. The same narration is often repeated within a
book in near identical words, so reading order breaks the ties: a Viterbi pass
picks the sequence of matches that reads through both editions most smoothly.
"""

from __future__ import annotations

import heapq
import math
from collections import Counter, defaultdict

from app.text import ar_compare_tokens

NULL_SCORE = 0.42  # a match has to beat this to be preferred over "no match"


def shingles(text: str, n: int = 3) -> frozenset:
    t = ar_compare_tokens(text)
    if len(t) < n:
        return frozenset([tuple(t)]) if t else frozenset()
    return frozenset(tuple(t[i : i + n]) for i in range(len(t) - n + 1))


def score(inter: int, a: int, b: int) -> tuple[float, float, float]:
    """(ranking score, containment of A in B, containment of B in A)."""
    ca, cb = inter / max(1, a), inter / max(1, b)
    hi, lo = max(ca, cb), min(ca, cb)
    return 0.75 * hi + 0.25 * lo, ca, cb


def most(hits: Counter, n: int) -> list[tuple]:
    """The n commonest, equal ones by their place. Counter.most_common leaves equals in
    the order they were met, which for sets of words changes from run to run."""
    return heapq.nsmallest(n, hits.items(), key=lambda x: (-x[1], x[0]))


def candidates(src: list[frozenset], dst: list[frozenset], top: int = 8, max_df: int = 400):
    inv: dict = defaultdict(list)
    for j, s in enumerate(dst):
        for g in s:
            inv[g].append(j)
    out = []
    for s in src:
        hits: Counter = Counter()
        for g in s:
            js = inv.get(g)
            if js and len(js) <= max_df:
                hits.update(js)
        best = []
        for j, _ in most(hits, top * 3):
            sc, ca, cb = score(len(s & dst[j]), len(s), len(dst[j]))
            best.append((sc, j, ca, cb))
        best.sort(reverse=True)
        out.append(best[:top])
    return out


def _step(prev: int, cur: int) -> float:
    if prev < 0:
        return 0.0
    if cur >= prev:
        return min(0.22, 0.02 * math.log2(1 + max(0, cur - prev - 1)))
    return min(0.34, 0.06 + 0.03 * math.log2(1 + prev - cur))


def viterbi(cands):
    """Choose one candidate (or none) per source text, favouring reading order."""
    states = [(-1, 0.0, None)]  # (last matched j, total, backpointer node)
    for best in cands:
        nxt = {}
        for sc, j, ca, cb in best:
            total, back = max(
                ((t + sc - _step(p, j), node) for p, t, node in states), key=lambda x: x[0]
            )
            if j not in nxt or nxt[j][1] < total:
                nxt[j] = (j, total, (back, (j, sc, ca, cb)))
        # "no match" keeps the last position so the next text still knows where we are
        for p, t, node in states:
            cand = (p, t + NULL_SCORE, (node, None))
            if p not in nxt or nxt[p][1] < cand[1]:
                nxt[p] = cand
        states = sorted(nxt.values(), key=lambda x: -x[1])[:24]
    node = max(states, key=lambda x: x[1])[2]
    path = []
    while node is not None:
        node, m = node
        path.append(m)
    return path[::-1]


def align(src_texts: list[str], dst_texts: list[str]):
    src = [shingles(t) for t in src_texts]
    dst = [shingles(t) for t in dst_texts]
    cands = candidates(src, dst)
    path = viterbi(cands)
    out = []
    for best, m in zip(cands, path):
        if m is None:
            out.append(None)
            continue
        j, sc, ca, cb = m
        rival = max((c[0] for c in best if c[1] != j), default=0.0)
        out.append({"j": j, "score": round(sc, 4), "ca": round(ca, 4), "cb": round(cb, 4), "rival": round(rival, 4)})
    return out
