"""How well the search does. This takes a few minutes: it asks about 170 questions.

The first tests use questions written by someone who had seen neither the code nor
the lists of sayings and questions, only the texts. They are hard on purpose: long,
personal and full of slang. Asked for the first time, before anything was changed
because of them, they gave: wanted narration in the first three 46%, in the first ten
63%, no answer claimed where there is none. The floors sit a little under what was
measured after those changes. docs/METHODOLOGY.md has all the numbers.

The last test uses the questions the search was tuned on, and only guards against a
change that makes it worse.
"""

import pytest

from pipeline.gold import load

FLOOR = {"top3": 0.70, "top10": 0.76, "p1": 0.58, "p5": 0.32, "recall": 0.62, "none": 0.9, "sure": 0.35, "other_top10": 0.45}


def ask(client, questions):
    from app import main

    out = []
    for q in questions:
        res = main.engine.search(q["query"])
        hits = []
        for x in res.items:
            ids = {x["id"], *x["also"]}
            hits.append((bool(ids & q["key"]), bool(ids & q["relevant"]), ids))
        out.append((q, res, hits))
    return out


@pytest.fixture(scope="module")
def results(client):
    return ask(client, load("fresh"))


def share(xs):
    xs = list(xs)
    return sum(xs) / len(xs)


def within(n, hits):
    return share(any(k for k, *_ in h[:n]) for h in hits)


def test_the_narration_people_want_is_near_the_top(results):
    s = [(q, h) for q, _, h in results if q["kind"] == "specific" and q["lang"] == "en"]
    missed = [q["query"] for q, h in s if not any(k for k, *_ in h[:10])]
    top3, top10 = within(3, [h for _, h in s]), within(10, [h for _, h in s])
    print(f"English: wanted narration in the first 3: {top3:.0%}, in the first 10: {top10:.0%}; missed: {missed}")
    assert top3 >= FLOOR["top3"] and top10 >= FLOOR["top10"]


def test_other_languages(results):
    s = [h for q, _, h in results if q["kind"] == "specific" and q["lang"] != "en"]
    print(f"other languages: in the first 3: {within(3, s):.0%}, in the first 10: {within(10, s):.0%}")
    assert within(10, s) >= FLOOR["other_top10"]


def test_what_comes_first_is_relevant(results):
    s = [h for q, _, h in results if q["kind"] == "specific" and q["lang"] == "en"]
    p1, p5 = share(bool(h) and h[0][1] for h in s), share(share(r for _, r, _ in h[:5]) if h else 0 for h in s)
    print(f"first result relevant: {p1:.0%}, of the first five: {p5:.0%}")
    assert p1 >= FLOOR["p1"] and p5 >= FLOOR["p5"]


def test_most_related_narrations_are_shown(results):
    r = []
    for q, _, h in results:
        if q["relevant_sets"]:
            got = {i for _, _, ids in h for i in ids}
            r.append(share(bool(one & got) for one in q["relevant_sets"]))
    print(f"share of the known related narrations that are shown: {share(r):.0%}")
    assert share(r) >= FLOOR["recall"]


def test_it_admits_when_there_is_no_answer(results):
    none = [(q["query"], r.confident) for q, r, _ in results if q["kind"] == "none"]
    real = [(q["query"], r.confident) for q, r, _ in results if q["kind"] != "none" and q["lang"] == "en"]
    print("answered though there is nothing:", [q for q, c in none if c], "| wrongly unsure:", [q for q, c in real if not c])
    assert share(not c for _, c in none) >= FLOOR["none"] and share(c for _, c in real) >= FLOOR["sure"]


def test_the_questions_it_was_tuned_on_still_work(client):
    got = ask(client, load()[::3])
    own = [h for q, _, h in got if q["kind"] == "specific" and not q.get("translated")]
    foreign = [h for q, _, h in got if q["kind"] == "specific" and q.get("translated")]
    claimed = [q["query"] for q, r, _ in got if q["kind"] == "none" and r.confident]
    print(f"tuning questions: first 3 {within(3, own):.0%}, first 10 {within(10, own):.0%}; translated: {within(3, foreign):.0%}, {within(10, foreign):.0%}; claims without an answer: {claimed}")
    assert within(3, own) >= 0.93 and within(10, own) >= 0.93 and within(3, foreign) >= 0.75 and within(10, foreign) >= 0.83 and not claimed
