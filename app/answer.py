"""Answering from the narrations themselves.

The built-in answer is made only of exact quotations: the passages, out of the
authentic narrations found, that respond most directly to the question. Each is
a slice of the stored text, so it cannot say anything the source does not.
"""

from __future__ import annotations

import re

from app import store
from app.search import LONG
from app.text import narration_end

# "b." (son of), initials and "i. e." do not end a sentence.
_END = re.compile(r"(?<![\s(]b)(?<![\s(]bt)(?<!\bi)(?<!\be)(?<!\bSt)(?<!\bDr)[.!?][\"'\u201d\u2019)\]]*(?=\s+[\"'\u201c\u2018(\[]*[A-Z0-9]|\s*$)")


def spans(text: str) -> list[tuple[int, int]]:
    """Sentences as (start, end), long ones broken at clause marks."""
    out, at = [], 0
    for m in _END.finditer(text):
        out.append((at, m.end()))
        at = m.end()
    if text[at:].strip():
        out.append((at, len(text)))
    fine = []
    for a, b in out:
        while a < b and text[a].isspace():
            a += 1
        while len(text[a:b].split()) > 60:
            cut = [m.end() for m in re.finditer(r"[,;:](?=\s)", text[a:b]) if 18 <= len(text[a : a + m.end()].split()) <= 58]
            if not cut:
                break
            fine.append((a, a + cut[-1]))
            a += cut[-1]
            while a < b and text[a].isspace():
                a += 1
        if a < b:
            fine.append((a, b))
    return fine


def windows(text: str) -> list[tuple[int, int]]:
    s = spans(text)
    out = list(s)
    for (a, m), (_, b) in zip(s, s[1:]):
        if len(text[a:b].split()) <= 48:  # a question and its reply belong together
            out.append((a, b))
    return out


WHOLE = 85  # words: a narration this short is always quoted in full


# A sentence that leans on the one before it: "He said, 'Yes.'" answers nobody.
_LEANS = re.compile(
    r"^[\W_]*(?:He|She|They|We|It|His|Her|Their|Him|Them|That|This|These|Those|Then|Thereupon|Thereafter|And|So|But|Or|Nor|Also|Otherwise|Both|Neither|Yes|No"
    r"|(?:On|Upon|At|After|With) (?:that|this|which|hearing)|(?:The|the) (?:man|woman|people|others?|former|latter|boy|slave|Jew|bedouin)|I (?:said|asked|replied|then))\b"
)
MOST = 150  # words: how far an excerpt may grow to be understood


def _around(text: str, a: int, b: int) -> tuple[int, int]:
    """Widen a passage to the sentences beside it. A line on its own can say the
    opposite of the narration it was taken from, for example when a narrator
    repeats a claim in order to deny it."""
    s = spans(text)
    i = next((k for k, (x, y) in enumerate(s) if y > a), 0)
    j = next((k for k in range(len(s) - 1, -1, -1) if s[k][0] < b), len(s) - 1)
    while True:
        grown = False
        if j + 1 < len(s) and len(text[s[i][0] : s[j + 1][1]].split()) <= WHOLE:  # what follows matters most
            j, grown = j + 1, True
        if i > 0 and len(text[s[i - 1][0] : s[j][1]].split()) <= WHOLE:
            i, grown = i - 1, True
        if not grown:
            break
    if len(text[: s[j][1]].split()) <= MOST:
        i = 0  # told from its beginning whenever that is not too long
    size = lambda: len(text[s[i][0] : s[j][1]].split())  # noqa: E731
    # A question is quoted with its answer, and an answer with its question.
    while j + 1 < len(s) and re.search(r"[?:]\W*$", text[s[i][0] : s[j][1]]) and len(text[s[i][0] : s[j + 1][1]].split()) <= MOST:
        j += 1
    while i > 0 and _LEANS.match(text[s[i][0] : s[i][1]]) and size() + len(text[s[i - 1][0] : s[i - 1][1]].split()) <= MOST:
        i -= 1
    return s[i][0], max(b, s[j][1])


def opens_at(engine, q: str, text: str, lang: str) -> int:
    """Where in a long narration the passage begins that the question is about."""
    if len(text.split()) <= WHOLE:
        return 0
    parts = windows(text)[:80]
    return max(zip(engine.closeness(q, [text[a:b] for a, b in parts], lang).tolist(), parts), key=lambda x: x[0])[1][0] if parts else 0


def closest_is_weak(items: list[dict]) -> dict | None:
    """The narration nearest to the question, when scholars do not accept it (or not
    all of them) and no accepted one comes near it: the reader most likely has this
    one in mind, and should hear first how it is graded."""
    top = max(items, key=lambda x: x["p"], default=None)
    if top is None or top["tier"] <= 2 or top["p"] < 0.6 or any((x.get("direct") or x.get("clear")) and x["tier"] <= 2 for x in items):
        return None
    return top if top.get("direct") and top["tier"] != 6 or top["p"] - max((x["p"] for x in items if x["tier"] <= 2), default=0.0) >= 0.12 else None


GAP = 2.0  # set on the development questions: fewer quotations, no question loses its good one


def evidence(engine, q: str, items: list[dict], lang: str, sure: float, most: int = 4, topic: bool = False) -> list[dict]:
    """The acceptable narrations that respond most directly, short ones in full
    and long ones by the passage that matters with the sentences around it."""
    least = 0.0 if topic else sure  # a topic brings its own ranking
    weak = None if topic else closest_is_weak(items)
    if weak and weak.get("direct"):
        return []  # it quotes a narration that is not accepted: the page says so, and others would only share some of its words
    pool = sorted((x for x in items if x["tier"] <= 2 and engine.has_en[x["id"]] and x["p"] >= least), key=lambda x: -x["rank"])[:9]
    # A question that quotes or names a narration is answered by that narration.
    pool = [x for x in pool if x.get("direct")] or [x for x in pool if x.get("clear")] or pool
    if not pool:
        return []
    c = store.db()
    texts, owner = [], []
    whole = [c.execute("SELECT text_en FROM hadith WHERE id=?", (x["id"],)).fetchone()[0] for x in pool]
    full = [t[: narration_end(t)].rstrip() for t in whole]  # the narration, without the compiler's remarks after it
    for k, t in enumerate(full):
        if len(t.split()) <= WHOLE:
            texts.append(t)
            owner.append((k, 0, len(t)))
        else:
            for a, b in windows(t)[:60]:
                texts.append(t[a:b])
                owner.append((k, a, b))
    score = engine.closeness(q, texts, lang)
    best: dict[int, tuple] = {}
    for s, (k, a, b) in zip(score.tolist(), owner):
        if k not in best or s > best[k][0]:
            best[k] = (s, a, b)
    out = []
    # In a question that tells a story the small reading model loses the point, so it
    # only picks the passage there, not the narration.
    trust = 0.0 if topic else 0.05 if lang == "en" and len(q.split()) >= LONG else 0.5
    fit = {k: trust * s + 6 * pool[k]["rank"] for k, (s, _, _) in best.items()}
    if pool[0].get("direct") or pool[0].get("clear"):
        fit = {k: pool[k]["p"] for k in fit}  # in the order in which they were named
    for k, (s, a, b) in sorted(best.items(), key=lambda kv: -fit[kv[0]]):
        if fit[k] < max(fit.values()) - GAP:
            break  # one good quotation is a better answer than one good and three loose ones
        t = full[k]
        if (a, b) != (0, len(t)):
            a, b = _around(t, a, b)
        out.append({"id": pool[k]["id"], "p": pool[k]["p"], "score": s, "start": a, "end": b, "text": t[a:b], "before": bool(t[:a].strip()), "after": bool(whole[k][b:].strip())})
    return sorted(out[:most], key=lambda e: next(x["tier"] for x in pool if x["id"] == e["id"]))  # the soundest first; otherwise the most direct
