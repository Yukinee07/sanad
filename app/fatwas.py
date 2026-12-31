"""The fatwas: what scholars answered when they were asked, and the narrations they cite.

A fatwa is an opinion, so nothing here grades one. It is shown in the words of the
body that gave it, under its name, with the grading of every narration it cites.
"""

from __future__ import annotations

import json
import os
import re
from collections import Counter
from functools import lru_cache

import numpy as np

from app import glossary, store
from app.text import en_index_text, is_arabic, is_urdu, ur_index_text

# id: (name, what it says of itself, its site)
BODIES = {
    "islamqa": ("Islam Q&A", "Answers supervised by Shaykh Muhammad Saalih al-Munajjid, online since 1997", "https://islamqa.info/en"),
    "islamweb": ("IslamWeb", "Answers prepared and approved by a committee headed by Dr. 'Abdullaah al-Faqeeh", "https://www.islamweb.net/en/fatawa/"),
    "daralifta": ("Dar al-Ifta, Egypt", "Egypt's official fatwa body, founded in 1895", "https://www.dar-alifta.org/en"),
    "seekers": ("SeekersGuidance", "Answers signed by its scholars, filed under the Hanafi, Shafi'i or Maliki school where they follow one", "https://seekersguidance.org/answers/"),
    "deoband": ("Darul Uloom Deoband", "The fatwa department of the seminary at Deoband in India, founded in 1892. It follows the Hanafi school and answers in Urdu and English", "https://darulifta-deoband.com/en"),
    "banuri": ("Banuri Town, Karachi", "The fatwa department of Jamia Uloom-ul-Islamia, founded in 1954 by Allama Muhammad Yusuf Banuri. It follows the Hanafi school and answers in Urdu", "https://www.banuri.edu.pk/darulifta"),
}
# Bodies that do not allow anyone to publish their fatwas elsewhere, and where they say so. Their
# fatwas are found by title and tied to the hadith they quote, and they are read on the body's own
# site. Once a body agrees, take it out here and run pipeline.build_fatwas and pipeline.link again.
# HADITH_ONLY_LINK="deoband,seekers" does the same for others, without building anything anew.
ONLY_LINKED = {"banuri": "https://www.banuri.edu.pk/readquestion/144508101251/25-02-2024"}
LINKED = set(ONLY_LINKED) | {b.strip() for b in os.environ.get("HADITH_ONLY_LINK", "").split(",") if b.strip() in BODIES}

_ALLAH = r"(?:allaa?h|god)"
_GREETINGS = [re.compile(x, re.I) for x in (
    # "All perfect praise be to Allah, the Lord of the worlds. I testify that ... Messenger."
    rf"(?:all |a ll )?(?:perfect )?(?:and complete )?praises?(?: and thanks)? (?:is due |are due |is |are |be |to be |belongs? )?(?:to|for) (?:be )?{_ALLAH}\b(?: \([^)]*\))?[^.]{{0,170}}\.",
    r"(?:i|we) (?:testify|bear witness) that\b[^.]{0,260}\.",
    rf"(?:and )?(?:may )?(?:(?:his |the )?(?:peace|blessings)|{_ALLAH} (?:exalt|bless|send))\b[^.]{{0,60}}\b(?:upon|prophet|muhammad|mention)\b[^.]{{0,200}}\.",
    rf"we ask {_ALLAH} to exalt his mention\b[^.]{{0,160}}\.",
    rf"in the name of {_ALLAH},?(?: (?:the )?(?:most |all[- ]?|ever[- ]?|especially |entirely )?(?:merciful|gracious|compassionate|beneficent|clement)[,;]?(?: and)?){{0,3}}[.,;]?",
    # "Wa alaikum assalam wa rahmatullahi wa barakatuh"
    r"(?=.{0,14}(?:sala+m|kum\b))(?:(?:w[ae]?['’`‘]?|as|us|al|ul|and|the|his|be|upon|you|of|peace|mercy|blessings)?[ -]?['’`‘]?(?:as-?|us-?|al-?)?(?:s+ala+mu?\w*|[aeu]?l?[ae]?[iy]{0,2}y?a?kumu?|al[ae][iy]+kumu?|rahmat\w*|u?ll?ah[iu]?|allah|barak\w*|mercy|peace|you)\b[\s,.!:-]*){1,9}",
    r"(?:jazak\w*|thank you|thanks|many thanks)\b[^.!?]{0,110}[.!]",
    r"(?:i|we) (?:pray|hope|trust|ask allah)\b[^.!?]{0,70}\b(?:well|health|faith|iman|state|spirits?|finds? you)\b[^.!?]{0,60}[.!]",
    rf"may {_ALLAH}(?: most high| the exalted)? (?:reward|bless|alleviate|guide|grant|facilitate|make|give|increase|help|protect|ease|preserve|accept)\b[^.!?]{{0,170}}[.!](?: (?:a+m[ie]+n)[.!]?)?",
    r"(?:dear|respected) (?:questioner|brother|sister|reader|friend|sir)\b[^.,:!]{0,40}[.,:!]",
    r"answer ?:", r"question ?:", r"a+m[ie]+n[.!]", r"[^\w\"“‘'(\[]+(?=[\w\"“‘'(\[])",
)]
LIKE = {"en": 0.72, "ur": 0.78}  # two questions this close ask about the same thing
# How close a fatwa's question must be to the one asked, by the language of the question.
# Questions about the faith find one at 0.5 or more; "how do I fix my laptop screen" and its
# like stay below 0.3. The model for other languages puts everything closer: there the like
# reach 0.67, and in Urdu 0.70. Just above that come fatwas on another matter, such as zakat
# for a question about the aqiqah, so the line is a little higher. See docs/METHODOLOGY.md.
LEAST = {"en": 0.42, "other": 0.69, "ur": 0.72}
# The same for the fatwas in Urdu, where the unrelated reach 0.65, 0.66 and 0.715
LEAST_UR = {"en": 0.655, "other": 0.67, "ur": 0.73}
NAMED = {"en": 0.63, "ur": 0.60}  # enough for a fatwa in the other language that names what the question is about
BELOW_BEST = 0.16  # nor is one shown that is this much further off than the best
CLEAR = {"en": 0.72, "other": 0.90}  # where the best has the very words of the question, it counts as this
_SENTENCE = re.compile(r"(?<!\bDr)(?<!\bSh)(?<!\bno)(?<!\bvol)(?<!\bp)(?<!\bb)(?<!\bpp)(?<!\bProf)(?<!\bi\.e)(?<!\be\.g)(?<!\bpbuh)[.!?][\"”’')\]]{0,3}\s+(?=[\"“‘'(\[]?[A-Z0-9])")
_SENTENCE_UR = re.compile(r"[۔؟!][\"”’')\]]{0,3}\s*")
_POINT_UR = re.compile(r"(?<=[\s۔:؟])(?=[(\[][۰-۹0-9]{1,2}[)\]])")
_POINT = re.compile(r"(?<=[\s.:;”\"\])])(?=(?:First(?:ly)?|Second(?:ly)?|Third(?:ly)?|Fourth(?:ly)?|Fifth(?:ly)?|Sixth(?:ly)?|Seventh(?:ly)?|Finally|Lastly)\s?[:,]\s|(?:\(?[1-9]\d?\s?[-–.)]|•|[-–])\s+[\"“‘'(]?[A-Z])")


def opens(answer: str, question: str = "", heads: list[str] = (), author: str = "") -> int:
    """Where an answer comes to the point, after the praise, the greetings, and the
    question where it is printed once more."""
    at = 0
    if m := re.match(r"Answered by:?\s+", answer):
        name = author.split()[-1] if author else ""
        at = answer.find(name, 0, 90) + len(name) if name and name in answer[:90] else m.end()
    asked = question.split()
    if len(asked) >= 5:
        again = re.compile(r"\s+".join(map(re.escape, asked[-5:]))).search(answer, 0, at + len(question) + 260)
        if again and len(answer) - again.end() > 20:
            at = again.end()
        elif re.match(r"\s*Question\b", answer[at:]) and (m := re.search(r"\b(?:Answer:?\s|In the [Nn]ame of|In this video)", answer[at : at + 2600])):
            at += m.start()
    for _ in range(9):
        m = next((m for rx in _GREETINGS if (m := rx.match(answer, at)) and m.end() > at), None)
        if m is None or len(answer) - m.end() < 20:
            break
        at = m.end() + len(answer[m.end() :]) - len(answer[m.end() :].lstrip())
    for h in heads[:1]:
        if answer.startswith(h, at) and len(answer) - at - len(h) > 40:
            at += len(h)
            at += len(answer[at:]) - len(answer[at:].lstrip(" :.-"))
    return at


def excerpt(answer: str, at: int, most: int = 52, lang: str = "en") -> tuple[int, int]:
    """The first words of the answer proper, cut at the end of a sentence where one is near."""
    words = [m.end() for m in re.finditer(r"\S+", answer[at : at + 1200])]
    if len(words) <= most:
        return at, at + (words[-1] if words else 0)
    ends = [m.start() + len(m[0].rstrip()) for m in (_SENTENCE if lang == "en" else _SENTENCE_UR).finditer(answer[at : at + words[most - 1]])]
    good = [e for e in ends if len(answer[at : at + e].split()) >= 14]
    return at, at + (good[-1] if good else words[most - 1])


def paragraphs(answer: str, heads: list[str], quotes: list[tuple[int, int]] = (), lang: str = "en") -> list[tuple[str, int, int]]:
    """("h" or "p", start, end). Two of the sources lost their line breaks on the way.
    Only the white space between sentences is changed, never a word."""
    point, sentence = (_POINT, _SENTENCE) if lang == "en" else (_POINT_UR, _SENTENCE_UR)
    marks: list[tuple[int, int]] = []
    at = 0
    for h in heads:
        if (p := answer.find(h, at)) >= 0:
            marks.append((p, p + len(h)))
            at = p + len(h)
    out: list[tuple[str, int, int]] = []

    def plain(a: int, b: int) -> None:
        for m in re.finditer(r"(?:(?!\n\n).)+", answer[a:b], re.S):
            s, e = a + m.start(), a + m.end()
            cut, breaks = s, []
            points = {s + x.start() for x in point.finditer(answer[s:e])}
            for x in sorted(points | {s + x.end() for x in sentence.finditer(answer[s:e])}):
                if any(q <= x < r for q, r in quotes):
                    continue
                n = len(answer[cut:x].split())
                if x in points and n >= 4 or n >= 75 and len(answer[x:e].split()) >= 12:
                    breaks.append(x)
                    cut = x
            for p, q in zip([s, *breaks], [*breaks, e]):
                if answer[p:q].strip():
                    lead = len(answer[p:q]) - len(answer[p:q].lstrip())
                    out.append(("p", p + lead, p + len(answer[p:q].rstrip())))

    at = 0
    for a, b in marks:
        plain(at, a)
        out.append(("h", a, b))
        at = b
    plain(at, len(answer))
    return out


def ready() -> bool:
    return (store.BUILD / "fatwa.db").exists() and (store.BUILD / "vec_fatwa.npy").exists() and (store.BUILD / "vec_titles.npy").exists()


@lru_cache(maxsize=4096)
def row(i: int) -> dict:
    return dict(store.db().execute("SELECT * FROM fx.fatwa WHERE id=?", (i,)).fetchone())


@lru_cache(maxsize=4096)
def cited(i: int) -> list[dict]:
    """The narrations a fatwa cites, in the order in which it does. `named`: it gives
    the book itself. If not, these are its words as our collections have them."""
    out: dict[int, dict] = {}
    for r in store.db().execute(
        """SELECT c.hadith_id h, c.named, c.quote_id q, q.start, q.end, h.slug, h.label, h.tier FROM fx.cites c JOIN fx.quote q ON q.id=c.quote_id JOIN hadith h ON h.id=c.hadith_id
           WHERE c.fatwa_id=? ORDER BY q.start, c.named DESC, c.sure DESC, c.hadith_id""", (i,)):
        x = out.setdefault(r["h"], {"id": r["h"], "slug": r["slug"], "label": r["label"], "tier": r["tier"], "grade": store.TIERS[r["tier"]][1], "named": False, "at": []})
        x["named"] = x["named"] or bool(r["named"])
        x["at"].append((r["start"], r["end"]))
    return list(out.values())


def short(i: int) -> dict:
    """The short form used in lists."""
    r = row(i)
    cites, linked = cited(i), r["body"] in LINKED
    words = "" if linked else re.sub(r"\s+", " ", r["answer"][r["opens"] : r["short"]]).strip()
    date = r["date"] or ""
    return {
        "body": r["body"], "body_name": BODIES[r["body"]][0], "num": r["num"], "title": r["title"], "mufti": r["mufti"], "school": r["school"],
        "year": (date.split("/")[-1] if date.endswith("AH") else date[:4]) or None, "lang": r["lang"], "linked": linked,
        "opening": words, "more": not linked and len(r["answer"]) > r["short"] + 3, "url": r["url"],
        "cites": [{k: c[k] for k in ("slug", "label", "tier", "grade")} for c in cites[:3]], "n_cites": len(cites),
    }


def find(body: str, num: str) -> int | None:
    r = store.db().execute("SELECT id FROM fx.fatwa WHERE body=? AND num=?", (body, num)).fetchone()
    return r[0] if r else None


def _bare(s: str) -> str:
    return re.sub(r"[\W_]+", " ", s).strip().lower()


def page(i: int, like: list[int]) -> dict:
    """Everything shown when one fatwa is opened. `like`: what other bodies answered to a similar question."""
    from app import detail

    r = row(i)
    cites, linked = cited(i), r["body"] in LINKED
    answer, heads = "" if linked else r["answer"], json.loads(r["heads"] or "[]")
    spans: dict[tuple[int, int], list[int]] = {}
    for n, c in enumerate(cites, 1):
        for at in c["at"]:
            spans.setdefault(at, []).append(n)
    clear: list[tuple[int, int, list[int]]] = []  # a quotation inside another one is not marked twice
    for (a, b), ns in sorted(spans.items(), key=lambda x: (x[0][0], -x[0][1])):
        if clear and a < clear[-1][1]:
            clear[-1][2].extend(n for n in ns if n not in clear[-1][2])
        else:
            clear.append((a, b, list(ns)))
    paras = []
    for kind, a, b in paragraphs(answer, heads, [(x, y) for x, y, _ in clear], r["lang"]):
        segs, at = [], a
        for x, y, ns in clear:
            if y <= a or x >= b:
                continue
            if x > at:
                segs.append({"t": answer[at:x]})
            segs.append({"t": answer[max(x, a) : min(y, b)], "c": ns if y <= b else [], "q": True})
            at = min(y, b)
        if at < b:
            segs.append({"t": answer[at:b]})
        paras.append({"kind": kind, "segs": segs})
    about = store.db().execute("SELECT about FROM fx.author WHERE id=?", (r["author"],)).fetchone() if r["author"] else None
    name, says, site = BODIES[r["body"]]
    return {
        **short(i), "date": r["date"], "topic": r["topic"], "question": r["question"] if not linked and _bare(r["question"]) != _bare(r["title"]) else None, "paras": paras,
        "cited": [{**detail.card(c["id"]), "n": n, "named": c["named"]} for n, c in enumerate(cites, 1)],
        "about": about[0] if about and not linked else None, "body_says": says, "body_site": site, "like": [short(j) for j in like], "asks": ONLY_LINKED.get(r["body"]),
    }


@lru_cache(maxsize=2048)
def citing(slug: str) -> dict[str, list[tuple[int, bool]]]:
    """By language, (fatwa, does it cite this very entry) for the fatwas that cite a narration,
    here or where another collection has it in the same words. The bodies take turns."""
    from app import detail

    c = store.db()
    h = c.execute("SELECT * FROM hadith WHERE slug=?", (slug,)).fetchone()
    if h is None:
        return {"en": [], "ur": []}
    if h["source_id"]:  # an anthology quotes it from there
        h = c.execute("SELECT * FROM hadith WHERE id=?", (h["source_id"],)).fetchone()
    own = {h["id"]}
    twins = {c.execute("SELECT id FROM hadith WHERE slug=?", (x["slug"],)).fetchone()[0] for x in detail.parallels(h)["collections"]}
    marks = lambda ids: ",".join("?" * len(ids))  # noqa: E731
    q = "SELECT fatwa_id, max(hadith_id IN ({})) own FROM fx.cites WHERE hadith_id IN ({}) GROUP BY 1"
    every = own | twins
    turn: Counter = Counter()
    ranked: dict[str, list] = {"en": [], "ur": []}
    for r in c.execute(f"SELECT f.id, f.body, f.lang, x.own, (SELECT count(DISTINCT hadith_id) FROM fx.cites WHERE fatwa_id=f.id) n FROM ({q.format(marks(own), marks(every))}) x JOIN fx.fatwa f ON f.id=x.fatwa_id ORDER BY x.own DESC, n, f.id", (*own, *every)):
        turn[r["body"], r["lang"]] += 1
        ranked[r["lang"]].append((turn[r["body"], r["lang"]], r["id"], bool(r["own"])))
    return {lang: [(i, o) for _, i, o in sorted(found, key=lambda x: (x[0], not x[2]))] for lang, found in ranked.items()}


@lru_cache(maxsize=1)
def bodies() -> list[dict]:
    return [
        {"id": r["id"], "name": BODIES[r["id"]][0], "says": BODIES[r["id"]][1], "site": BODIES[r["id"]][2], "n": r["n"], "n_ur": r["n_ur"], "cites": r["cites"],
         "linked": r["id"] in LINKED, "asks": ONLY_LINKED.get(r["id"])}
        for r in store.db().execute("SELECT * FROM fx.body ORDER BY sort")
    ]


def first_of_each(found: list[tuple[int, float]], most: int = 6) -> list[int]:
    """The best answer of each body, so that no one of them speaks for the rest."""
    out: dict[str, int] = {}
    for i, _ in found:
        out.setdefault(row(i)["body"], i)
    return list(out.values())[:most]


class Finder:
    """Finds the fatwas whose question is like the one asked.

    Those in English come first in the file and have vectors of the English model. All of them
    have one of the multilingual model, for the fatwas in Urdu and for questions in other
    languages. These are many, so they are kept in a short form that finds the likely ones,
    and only those are then compared in full."""

    SHORT = 256

    def __init__(self) -> None:
        b = store.BUILD
        self.vec = np.load(b / "vec_fatwa.npy").astype(np.float32)
        self.titles = np.load(b / "vec_titles.npy", mmap_mode="r")  # read only for the best candidates
        self.full = np.load(b / "vec_fatwa_m.npy", mmap_mode="r")
        rows = store.db().execute("SELECT id, body, title, lang, CASE lang WHEN 'en' THEN substr(question, 1, 700) END q, substr(answer, opens + 1, 160) a FROM fx.fatwa ORDER BY id").fetchall()
        self.n_en = sum(r["lang"] == "en" for r in rows)
        assert len(self.vec) == self.n_en and len(rows) == len(self.full) and rows[-1]["id"] == len(rows), "the fatwa vectors are out of step: run pipeline.embed_corpus"
        assert all(r["lang"] == "en" for r in rows[: self.n_en]), "the fatwas in English have to come first"
        some = self.full[:: max(1, len(self.full) // 20_000)].astype(np.float32)
        self.turn = np.linalg.eigh(some.T @ some)[1][:, -self.SHORT :].astype(np.float32)  # the directions in which they differ most
        self.brief = np.concatenate([self.full[a : a + 20_000].astype(np.float32) @ self.turn for a in range(0, len(self.full), 20_000)])
        self.body = np.array([r["body"] for r in rows])
        self.asked = [(r["title"], r["q"]) for r in rows[: self.n_en]]
        self.begins = [hash(r["a"] or r["title"]) for r in rows]  # the same answer is sometimes printed under two numbers

    def _near(self, ask_m: np.ndarray, a: int, b: int, k: int = 400) -> dict[int, float]:
        """The closest among the fatwas from a to b, by the multilingual model."""
        s = self.brief[a:b] @ (ask_m @ self.turn)
        pool = np.sort(np.argpartition(-s, k)[:k] if len(s) > k else np.arange(len(s))) + a
        return dict(zip(pool.tolist(), (self.full[pool].astype(np.float32) @ ask_m).tolist()))

    def find(self, q: str, ask: np.ndarray, ask_m: np.ndarray, lang: str, read, most: int = 60, urdu: bool | None = None) -> dict[str, list[tuple[int, float]]]:
        """By language, (fatwa, how close) for the fatwas that answer much the same question, the
        closest first. The language of the question comes first."""
        urdu = is_urdu(q) if urdu is None else urdu
        asked = "ur" if urdu else "en" if lang == "en" else "other"
        named = glossary.subjects(q)  # what it is about, in the words of the other language
        in_en, in_ur = (named, set()) if is_arabic(q) else (set(), named)
        en = self._english(q, ask, read) if lang == "en" else self._best(self._near(ask_m, 0, self.n_en), NAMED["en"] if in_en else LEAST[asked], in_en)
        ur = self._best(self._near(ask_m, self.n_en, len(self.full)), NAMED["ur"] if in_ur else LEAST_UR[asked], in_ur)
        if lang != "en" and len(words := ur_index_text(q).split()) <= 2 and (hits := self._titled(words)):  # a topic, such as "backbiting"
            told = {j: float(self.full[j].astype(np.float32) @ ask_m) for j in hits if j >= self.n_en}
            ur = sorted({**dict(ur), **told}.items(), key=lambda x: (-x[1], x[0]))
        found = {"en": self._once(en)[:most], "ur": self._once(ur)[:most]}
        return dict(sorted(found.items(), key=lambda x: (x[0] == "ur") != urdu))

    def _naming(self, near: list[int], named: set[frozenset[str]]) -> set[int]:
        """Those that name everything the question names, in the title or early in what was asked."""
        text = {j: en_index_text(f"{self.asked[j][0]} {' '.join(self.asked[j][1].split()[:60])}") for j in near if j < self.n_en}
        ids = ",".join(str(j + 1) for j in near if j >= self.n_en)
        text |= {i - 1: glossary.spoken(t) for i, t in store.db().execute(f"SELECT id, title || ' ' || substr(question, 1, 400) FROM fx.fatwa WHERE id IN ({ids})")}
        return {j for j, t in text.items() if all(any(f" {w} " in f" {t} " for w in words) for words in named)}

    @staticmethod
    def _titled(words: list[str], most: int = 5000) -> list[int]:
        """Every fatwa with these words in its title."""
        q = "title : (" + " AND ".join(f'"{w}"' for w in words) + ")"
        return [r[0] for r in store.db().execute("SELECT rowid - 1 FROM fx.words WHERE words MATCH ? LIMIT ?", (q, most)).fetchall()] if words else []

    def _best(self, rank: dict[int, float], least: float, named: set[frozenset[str]] = frozenset(), clear: float = CLEAR["other"]) -> list[tuple[int, float]]:
        order = sorted((x for x in rank.items() if x[1] >= least), key=lambda x: (-x[1], x[0]))
        if named:
            fit = self._naming([j for j, _ in order], named)
            order = [x for x in order if x[0] in fit]
        return [x for x in order if x[1] >= min(order[0][1], clear) - BELOW_BEST]

    def _once(self, order: list[tuple[int, float]]) -> list[tuple[int, float]]:
        out, seen = [], set()
        for j, r in order:
            if (key := (self.body[j], self.begins[j])) not in seen:
                seen.add(key)
                out.append((j + 1, round(r, 3)))
        return out

    def _english(self, q: str, ask: np.ndarray, read) -> list[tuple[int, float]]:
        s = self.vec @ ask
        pool, least = np.argpartition(-s, 250)[:250], LEAST["en"]
        words = en_index_text(q).split()
        if len(words) <= 2:  # a topic, such as "backbiting": every fatwa with the word in its title
            pool, least = np.union1d(pool, [j for j in self._titled(words) if j < self.n_en]).astype(int), 0.36
        # A short question is most like a title. A story is most like another person's story.
        pool, title = np.sort(pool), 0.55 if len(words) < 9 else 0.35
        order = self._best(dict(zip(pool.tolist(), ((1 - title) * s[pool] + title * (self.titles[pool].astype(np.float32) @ ask)).tolist())), least, clear=CLEAR["en"])
        if len(order) > 1:
            # two titles can be close and one of them beside the point: "pet accessories for dog owners"
            top = [j for j, _ in order[:24]]
            told = read(q, [f"{self.asked[j][0]}. {' '.join(self.asked[j][1].split()[:60])}" for j in top], "en").tolist()
            more = {j: 0.05 / (1 + np.exp(-(r - 2) / 2)) for j, r in zip(top, told)}
            order = sorted(((j, r + more.get(j, 0.0)) for j, r in order), key=lambda x: (-x[1], x[0]))
        return order

    def like(self, i: int, most: int = 3) -> list[int]:
        """What other bodies answered to a question close to this one."""
        if i <= self.n_en:
            s = self.vec @ self.vec[i - 1]
            near, least = [(int(j), float(s[j])) for j in np.argsort(-s)[:60]], LIKE["en"]
        else:
            near, least = sorted(self._near(self.full[i - 1].astype(np.float32), 0, len(self.full), 120).items(), key=lambda x: (-x[1], x[0])), LIKE["ur"]
        out: dict[str, int] = {}
        for j, r in near:
            if r < least or len(out) == most:
                break
            if self.body[j] != self.body[i - 1]:
                out.setdefault(self.body[j], j + 1)
        return list(out.values())
