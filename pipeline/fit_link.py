"""Fit and measure the judgement in pipeline/link.py: is this quotation that narration?

The examples are citations of Islam Q&A that are settled beyond doubt: the fatwa gives
a number, and the narration with that number is quoted, in its own Arabic words, at that
place in the Arabic edition of the fatwa. Half of the fatwas fit the weights. On the
other half the narration is looked for by the English words alone, as for the bodies
that give no numbers. Run: python -m pipeline.fit_link [show]"""

from __future__ import annotations

import json
import random
import sqlite3
import sys
from collections import defaultdict

import numpy as np

from app.same import same, telling
from app.text import ar_compare_tokens
from pipeline.fatwas import rows
from pipeline.link import BUILD, MODEL, Arabic, Narrations, Reading, stems, vectors


def settled(n: Narrations, con: sqlite3.Connection) -> list[tuple[int, int, str]]:
    """(quotation, narration, book) for every number that the Arabic edition bears out."""
    arabic = {r["id"]: r["answer"] for r in rows("islamqainfoar_qa")}
    places = defaultdict(list)
    for q, f, a, b, books, words in con.execute("SELECT q.id, q.fatwa_id, q.start, q.end, q.books, q.words FROM fx.quote q JOIN fx.fatwa f ON f.id=q.fatwa_id WHERE f.body='islamqa'"):
        places[f].append((q, a, b, json.loads(books), words))
    out = []
    for f, num in con.execute("SELECT id, num FROM fx.fatwa WHERE body='islamqa' ORDER BY id"):
        if num not in arabic or not any(no for *_, bs, _ in places[f] for _, no, *_ in bs):
            continue
        text = Arabic(arabic[num])
        for *_, books, _ in places[f]:
            for book, no, x, y in books:
                here = n.by_num.get((book, no), []) if no else []
                best = (0, None)
                for near in text.around(book, no) if here else []:
                    s = n.shared(n.threes(ar_compare_tokens(near)))
                    best = max(best, *((int(s[n.place[i]]), i) for i in here), key=lambda t: t[0])
                k, i = best
                if i is None or i not in n.words or k < 6 and not (k >= 3 and k >= 0.4 * n.size[n.place[i]]):
                    continue
                # which of the quotations near the number holds these words
                close = [(sum(n.cover(stems(w), i)), q) for q, a, b, _, w in places[f] if b > x - 900 and a < y + 900]
                if close and max(close)[0] >= 0.45:
                    out.append((max(close)[1], i, book))
    return sorted(set(out))


def fit(x: np.ndarray, y: np.ndarray, l2: float = 1e-3) -> tuple[np.ndarray, float]:
    m, s = x.mean(0), x.std(0) + 1e-9
    z, w = np.c_[(x - m) / s, np.ones(len(x))], np.zeros(x.shape[1] + 1)
    for _ in range(30):
        p = 1 / (1 + np.exp(-z @ w))
        w -= np.linalg.solve((z * (p * (1 - p))[:, None]).T @ z + l2 * len(y) * np.eye(len(w)), z.T @ (p - y) + l2 * len(y) * w)
    return w[:-1] / s, float(w[-1] - (w[:-1] / s * m).sum())


def main(show: bool) -> None:
    con = sqlite3.connect(f"file:{(BUILD / 'core.db').as_posix()}?mode=ro", uri=True)
    con.execute(f"ATTACH 'file:{(BUILD / 'fatwa.db').as_posix()}?mode=ro' AS fx")
    n = Narrations(con)
    cases = settled(n, con)
    print(len(cases), "quotations settled in Arabic", flush=True)
    random.Random(1).shuffle(cases)
    cases = cases[:5000]
    words, around = {}, {}
    for q, w, intro in con.execute("SELECT q.id, q.words, q.intro FROM fx.quote q JOIN fx.fatwa f ON f.id=q.fatwa_id WHERE f.body='islamqa'"):
        words[q], around[q] = w, intro
    quote, passage, owner = vectors()
    colls = np.array([n.coll[i] for i in owner])
    tell: dict[int, frozenset] = {}

    def alike(a: int, b: int) -> bool:
        for i in (a, b):
            if i not in tell:
                tell[i] = telling(n.ar[i])
        return a == b or same(tell[a], tell[b], n.group[a] is not None and n.group[a] == n.group[b])

    def right(a: int, true: int, text: list[str]) -> bool:
        """The narration itself, or one of the same event in which the quoted words are found."""
        return alike(a, true) or n.group[a] is not None and n.group[a] == n.group[true] and n.cover(text, a)[0] >= 0.55

    halves: list[list] = [[], []]
    places = {b: np.flatnonzero(colls == b) for b in set(colls.tolist())} | {"": np.arange(len(owner))}
    for a in range(0, len(cases), 250):
        part = cases[a : a + 250]
        close = passage @ np.stack([quote[q] for q, *_ in part]).astype(np.float32).T
        for (q, true, book), s in zip(part, close.T):
            best: dict[int, float] = {}
            for pool in (places[book], places[""]):
                for j in pool[np.argpartition(-s[pool], 12)[:12]]:
                    best[owner[j]] = max(best.get(owner[j], 0.0), float(s[j]))
            r = Reading(n, words[q], around[q])
            halves[q % 2].append((q, true, book, [(i, r.features(i, v), right(i, true, r.stems)) for i, v in best.items()]))
    x = np.array([f for *_, got in halves[0] for _, f, _ in got])
    y = np.array([ok for *_, got in halves[0] for *_, ok in got], float)
    w, b = fit(x, y)
    for left_out, name in ((None, "all signs"), (6, "without the Companion"), (7, "without what is counted")):
        keep = [k for k in range(x.shape[1]) if k != left_out]
        v, c = fit(x[:, keep], y)
        p1 = [max(((1 / (1 + np.exp(-(np.array(f)[keep] @ v + c))), ok) for i, f, ok in got if n.coll[i] == book), key=lambda t: t[0]) for q, true, book, got in halves[1]]
        o = sorted(p1, key=lambda t: -t[0])
        print(f"{name:26}", " | ".join(f"best {int(k * 100)}%: {np.mean([ok for _, ok in o[: int(k * len(o))]]):.1%}" for k in (0.5, 0.6, 0.7, 0.8, 0.9, 1)))
    judge = lambda fs: 1 / (1 + np.exp(-(np.array(fs) @ w + b)))  # noqa: E731
    wrong = []
    for name, inside in (("in the book it names", True), ("in any book", False)):
        res = []
        for q, true, book, got in halves[1]:
            pool = [g for g in got if not inside or n.coll[g[0]] == book]
            p = judge([f for _, f, _ in pool])
            k = int(np.argmax(p))
            res.append((float(p[k]), pool[k][2]))
            if not pool[k][2] and inside:
                wrong.append((float(p[k]), q, true, pool[k][0]))
        p, ok = np.array([r[0] for r in res]), np.array([r[1] for r in res])
        print(name, "|", " | ".join(f"from {c}: {(p >= c).mean():.0%} linked, {ok[p >= c].mean():.1%} as settled" for c in (0.3, 0.5, 0.6, 0.7, 0.8, 0.9)))
    MODEL.write_text(json.dumps({"w": [round(float(v), 4) for v in w], "b": round(b, 4), "number": 0.25}))
    if show:
        en = dict(con.execute("SELECT id, text_en FROM hadith"))
        for p, q, true, said in random.Random(3).sample(bad := [v for v in wrong if v[0] >= 0.6], min(14, len(bad))):
            print(f"\n{p:.2f} {words[q][:170]}\n   SAID {n.slug[said]}: {en[said][:190]!r}\n   TRUE {n.slug[true]}: {en[true][:150]!r}")


if __name__ == "__main__":
    main("show" in sys.argv)
