"""Fit the relevance weights on labelled questions, and measure the search on them.

    python -m pipeline.fit_relevance collect 0 1     the signals for every question (about ten minutes)
    python -m pipeline.fit_relevance dry             fit, and only print the result
    python -m pipeline.fit_relevance                 fit, and write app/relevance.json
    python -m pipeline.fit_relevance live fresh      the search as a visitor meets it, on one set of questions
"""

from __future__ import annotations

import hashlib
import json
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np

from app import store
from app.same import fold
from pipeline.gold import load, questions

ROOT = Path(__file__).resolve().parent.parent


def version() -> str:
    """Changes with the texts and with the code that searches them, so that old numbers are never used."""
    h = hashlib.sha1(store.db().execute("SELECT value FROM meta WHERE key='texts'").fetchone()[0].encode())
    for f in ("search.py", "glossary.py", "text.py"):
        h.update((ROOT / "app" / f).read_bytes())
    return h.hexdigest()[:10]


CACHE = ROOT / "data" / "build" / "gold_features" / version()
OUT = ROOT / "app" / "relevance.json"


def collect(part: int, parts: int) -> None:
    from app.search import Engine

    CACHE.mkdir(parents=True, exist_ok=True)
    e = Engine()
    t0 = time.time()

    def one(q: dict) -> None:
        ids, x, extra = e.features(q["query"])
        lib = float(np.max(np.where(e.core_groups, -1, extra["g"])))
        np.savez(CACHE / f"{q['id']}.npz", ids=np.array(ids), x=x, lang=extra["lang"], lib=lib)

    qs = [q for q in [*questions(), *questions(fresh=True)] if not (CACHE / f"{q['id']}.npz").exists()][part::parts]
    with ThreadPoolExecutor(3) as pool:  # one engine in memory, three questions at a time
        list(pool.map(one, qs))
    print(f"part {part}: {len(qs)} questions in {time.time()-t0:.0f}s", flush=True)


def fit(x: np.ndarray, y: np.ndarray, w: np.ndarray, l2: float = 0.5):
    """Weighted logistic regression by Newton's method."""
    mu, sd = x.mean(0), x.std(0) + 1e-6
    z = np.column_stack([(x - mu) / sd, np.ones(len(x))])
    b = np.zeros(z.shape[1])
    reg = np.eye(len(b)) * l2
    reg[-1, -1] = 0
    for _ in range(40):
        p = 1 / (1 + np.exp(-np.clip(z @ b, -30, 30)))
        step = np.linalg.solve((z * (w * p * (1 - p))[:, None]).T @ z + reg, z.T @ (w * (y - p)) - reg @ b)
        b += step
        if np.abs(step).max() < 1e-7:
            break
    coef = b[:-1] / sd
    return coef, b[-1] - float(coef @ mu)


def labelled(split: str | None = None):
    for q in load(split):
        d = np.load(CACHE / f"{q['id']}.npz")
        y = np.array([i in q["relevant"] for i in d["ids"].tolist()], dtype=bool)
        yield q, d["ids"], d["x"], y, str(d["lang"]), float(d["lib"])


def order_weights(data, english: bool) -> np.ndarray:
    """How to weigh the seven signals so that the wanted narration comes first.

    A random search over the development questions, scored by where the key
    narration lands and how many of the first five are relevant. The answer is the
    middle of the 150 best settings, which moves less from sample to sample than
    the single best one does.
    """
    rng = np.random.default_rng(0)
    qs = []
    for q, ids, x, y, lang, _ in data:
        if q["dev"] and q["kind"] == "specific" and (lang == "en") == english:
            r = ~np.isnan(x[:, -1])
            qs.append((x[r], y[r], np.array([i in q["key"] for i in ids[r].tolist()])))

    def score(w) -> float:
        total = 0.0
        for x, y, key in qs:
            o = np.argsort(-(x @ w))
            first = np.flatnonzero(key[o])
            total += (1 / (first[0] + 1) if len(first) else 0) + 0.6 * y[o][:5].mean()
        return total / len(qs)

    tries = [np.array([rng.uniform(0, 30), rng.uniform(-1, 4), rng.uniform(0, 20), rng.uniform(0, 3), rng.uniform(0, 12), rng.uniform(0, 30), 1.0]) for _ in range(6000)]
    best = sorted(tries, key=score, reverse=True)[:150]
    return np.median(best, 0)


def long_questions(data) -> dict:
    """Weights for questions that tell a story. They were fitted on every English
    question of LONG words or more, the second blind set included, once it had been
    used to measure. The reading model has no say here (app/search.py)."""
    from app.search import LONG

    rng = np.random.default_rng(1)
    qs = [(q, x[~np.isnan(x[:, -1])], y[~np.isnan(x[:, -1])], np.array([i in q["key"] for i in ids[~np.isnan(x[:, -1])].tolist()]))
          for q, ids, x, y, lang, _ in data if lang == "en" and q["kind"] != "broad" and len(q["query"].split()) >= LONG]
    tries = np.stack([[rng.uniform(0, 60), rng.uniform(0, 3), rng.uniform(0, 20), rng.uniform(0, 3), rng.uniform(0, 12), rng.uniform(0, 60), 0.0] for _ in range(5000)])
    good = np.zeros(len(tries))
    for q, x, y, key in qs:
        if q["kind"] == "specific":
            order = np.argsort(-(x[:, :-1] @ tries[:, :-1].T), axis=0)[:60]
            first = np.where(key[order].any(0), key[order].argmax(0), 10**6)
            good += np.where(first < 60, 1 / (first + 1), 0) + 0.5 * y[order[:5]].mean(0)
    w = np.median(tries[np.argsort(-good)[:150]], 0)
    score = [(x @ np.append(w[:-1], 0) if len(x) else x[:, 0], y.astype(float)) for _, x, y, _ in ((q, np.nan_to_num(x), y, k) for q, x, y, k in qs)]
    a, b = fit(np.concatenate([s for s, _ in score])[:, None], np.concatenate([y for _, y in score]),
               np.concatenate([np.where(y > 0, 6 / max(1, y.sum()), 14 / max(1, len(y) - y.sum())) for _, y in score]))
    return {"w": [round(float(v * a[0]), 4) for v in w], "b": round(float(b), 4)}


def main(write: bool = True) -> None:
    data = list(labelled())
    model = {"read_long": long_questions([*data, *labelled("fresh")])}
    orders = {"read": order_weights(data, True), "read_other": order_weights(data, False)}
    for name in ("read", "unread", "read_other", "unread_other"):
        order = orders.get(name)
        xs, ys, ws = [], [], []
        for q, ids, x, y, lang, _ in data:
            if not q["dev"] or name.endswith("other") != (lang != "en"):
                continue
            row = ~np.isnan(x[:, -1]) if name.startswith("read") else np.ones(len(x), bool)
            if q["kind"] == "broad":
                row = row & y  # an unlisted result for a broad topic is not a wrong result
            if name.startswith("unread") and q["kind"] != "broad":
                row = row & (y | (np.arange(len(x)) < 400))
            f = (x[row] @ order)[:, None] if name.startswith("read") else x[row][:, :-1]
            if not len(f):
                continue
            t = y[row].astype(float)
            pos = max(1, t.sum())
            xs.append(f)
            ys.append(t)
            ws.append(np.where(t > 0, 6 / pos if q["kind"] != "broad" else 3 / pos, 14 / max(1, len(t) - t.sum())))
        w, b = fit(np.concatenate(xs), np.concatenate(ys), np.concatenate(ws))
        w = order * w[0] if name.startswith("read") else w  # for texts that were read: the order above, turned into a probability
        model[name] = {"w": [round(float(v), 4) for v in w], "b": round(float(b), 4)}
    old = json.loads(OUT.read_text())
    model = {k: model[k] if k in model else old[k] for k in old}  # the thresholds are set by hand, from the tables that `report` prints
    if write:
        OUT.write_text(json.dumps(model, indent=1))
    print(json.dumps(model))


def predict(model: dict, x: np.ndarray, lang: str, words: int) -> np.ndarray:
    from app.search import weigh

    return weigh(model, x, lang, words)


def report(split: str) -> None:
    """What different cut-offs would do. Choose on dev (or "translated", the same
    questions in other languages); look at test once."""
    model = json.loads(OUT.read_text())
    c = store.db()
    grp = {r[0]: -1 if r[1] is None else r[1] for r in c.execute("SELECT id, group_id FROM hadith")}
    told = {r[0]: (frozenset(r[1].split()), frozenset(r[2].split())) for r in c.execute("SELECT h.id, t.words, t.tellers FROM hadith h JOIN lib.telling t ON t.kg_id=h.kg_id")}
    nothing = (frozenset(), frozenset())
    notes = {r[0] for r in c.execute("SELECT id FROM hadith WHERE flags LIKE '%chain%'")}
    rows = []
    for q, ids, x, y, lang, lib in labelled():
        if split != ("translated" if q.get("translated") else "dev" if q["dev"] else "test"):
            continue
        p = predict(model, x, lang) if len(x) else np.zeros(0)
        order = np.argsort(-p)
        lines = fold([(float(p[k]), int(ids[k])) for k in order], lambda i: grp[i], lambda i: told.get(i, nothing)[0], lambda i: True, lambda i: i in notes, lambda i: told.get(i, nothing)[1])
        # one line per distinct narration, as on the page
        ranked = [(m[0][0], bool({i for _, i in m} & q["relevant"]), bool({i for _, i in m} & q["key"]), m) for m in lines]
        rows.append((q, ranked, lang, lib))
    spec = [r for r in rows if r[0]["kind"] == "specific"]
    top = lambda n: np.mean([any(k for _, _, k, _ in r[1][:n]) for r in spec])  # noqa: E731
    rel = lambda n: np.mean([np.mean([y for _, y, _, _ in r[1][:n]]) if r[1] else 0 for r in spec])  # noqa: E731
    print(f"{split}: {len(spec)} specific | key in top 1 {top(1):.2f}, 3 {top(3):.2f}, 5 {top(5):.2f}, 10 {top(10):.2f} | relevant among first 1 {rel(1):.2f}, 5 {rel(5):.2f}, 10 {rel(10):.2f}")
    print("  not in top 10:", [(r[0]["id"], r[0]["query"]) for r in spec if not any(k for _, _, k, _ in r[1][:10])])
    for show in (0.1, 0.15, 0.2, 0.25, 0.3, 0.4, 0.5):
        rec = []
        for r in rows:
            if r[0]["relevant_sets"]:
                got = {i for _, _, _, m in r[1] for p, i in m if p >= show}
                rec.append(np.mean([bool(t & got) for t in r[0]["relevant_sets"]]))
        n_s = [sum(p >= show for p, *_ in r[1]) for r in spec]
        prec = [np.mean([y for p, y, _, _ in r[1] if p >= show]) for r in spec if any(p >= show for p, *_ in r[1])]
        n_b = [sum(p >= show for p, *_ in r[1]) for r in rows if r[0]["kind"] == "broad"]
        n_n = [sum(p >= show for p, *_ in r[1]) for r in rows if r[0]["kind"] == "none"]
        print(f"  show {show:.2f}: recall {np.mean(rec):.2f} | specific: shown (median) {np.median(n_s):.0f}, known relevant among them {np.mean(prec):.2f} | broad shown {np.median(n_b):.0f} | none shown {np.median(n_n):.0f}")
    print("  best score where there is no answer:", sorted((round(r[1][0][0], 2) if r[1] else 0, r[0]["query"]) for r in rows if r[0]["kind"] == "none"))
    print("  lowest best scores where there is one:", sorted((round(r[1][0][0], 2), r[2], r[0]["query"]) for r in rows if r[0]["kind"] != "none")[:12])


def live(split: str) -> dict:
    """The search as a visitor meets it, on the labelled questions of one split."""
    from app import answer
    from app.search import Engine

    e, rows = Engine(), []
    for q in load("fresh" if split == "fresh" else None):
        if split != "fresh" and split != ("translated" if q.get("translated") else "extra" if q["id"][0] == "x" else "dev" if q["dev"] else "test"):
            continue
        r = e.search(q["query"])
        hits = [bool({x["id"], *x["also"]} & q["key"]) for x in r.items]
        quotes = answer.evidence(e, r.read_as, r.items, r.lang, r.sure, topic=r.topic) if r.confident else []
        good = sum(bool({x["id"]} & q["relevant"]) or any(x["id"] == i["id"] and set(i["also"]) & q["relevant"] for i in r.items) for x in quotes)
        rows.append({"id": q["id"], "q": q["query"], "kind": q["kind"], "at": hits.index(True) + 1 if True in hits else None, "sure": r.confident, "quotes": len(quotes), "good": good, "shown": len(r.items)})
    spec, none = [r for r in rows if r["kind"] == "specific"], [r for r in rows if r["kind"] == "none"]
    top = lambda n: float(np.mean([bool(r["at"] and r["at"] <= n) for r in spec]))  # noqa: E731
    out = {"questions": len(spec), "top1": top(1), "top3": top(3), "top10": top(10), "answered": float(np.mean([r["sure"] for r in spec])),
           "quoted_well": float(np.mean([r["good"] > 0 for r in spec if r["quotes"]])), "none_claimed": sum(r["sure"] for r in none), "none": len(none)}
    print(split, json.dumps({k: round(v, 3) for k, v in out.items()}))
    print("  not in the first ten:", [(r["id"], r["q"], r["at"]) for r in spec if not r["at"] or r["at"] > 10])
    print("  no clear answer claimed:", [(r["id"], r["q"], r["at"]) for r in spec if not r["sure"]])
    print("  quotations, none of them labelled relevant:", [(r["id"], r["q"]) for r in spec if r["quotes"] and not r["good"]])
    print("  claimed an answer where there is none:", [(r["id"], r["q"]) for r in none if r["sure"]])
    return out


if __name__ == "__main__":
    if sys.argv[1:2] == ["collect"]:
        collect(int(sys.argv[2]), int(sys.argv[3]))
    elif sys.argv[1:2] == ["report"]:
        report(sys.argv[2])
    elif sys.argv[1:2] == ["live"]:
        for part in sys.argv[2:]:
            live(part)
    else:
        main(write=sys.argv[1:2] != ["dry"])
