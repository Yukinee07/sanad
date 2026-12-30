"""Find the hadith that a fatwa quotes in Arabic, and decide which narration it is.

The Urdu fatwas of Deoband and Banuri Town give a hadith in its own words before they
explain it. There is no translation in between, so the words can be compared one by one:
every run of three words in the fatwa is looked up among the runs of our narrations, and
the narration that explains a stretch of them is what is quoted there.

Five things look like a quotation of a hadith and are none. They are kept out as follows:

  names    "Hisham ibn Hakim ibn Hizam ibn Khuwaylid" stands in many a biography. Only
           telling words count, and the names of narrators are not among them.
  phrases  "he praised Allah and said: O people" opens any number of reports. A few
           telling words are enough only if they make up the quotation, or the narration.
  verses   what stands in the Qur'an is not counted.
  remarks  what al-Tirmidhi or Abu Dawud say about a narration belongs to their book, not
           to the narration.
  shared   the call to prayer, or a supplication found in several narrations: without a
           book that is named nobody can say which of them is meant, so there is no link.
"""

from __future__ import annotations

import json
import math
import re
import sqlite3
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path

import numpy as np

from app.same import same, telling
from app.text import ar_compare_tokens, ar_norm, ar_places, ar_plain
from pipeline.citations import flat, mentions
from pipeline.fatwas import rows

ROOT = Path(__file__).resolve().parent.parent
BUILD = ROOT / "data" / "build"
QURAN = ROOT / "data" / "raw" / "quran" / "simple-clean.txt"  # from tanzil.net
COMMON = 250  # a run of three words that more entries than this have in common proves nothing
REMARK = {"tirmidhi": "قال ابو عيسي", "abudawud": "قال ابو داود"}

# How the books are named, in letters of one shape (app.text.ar_plain)
_BOOKS = {
    "adab": r"الادب المفرد",
    "bukhari": r"بخاري",
    "muslim": r"(?:صحيح|الصحيح|الامام|امام|رواه|اخرجه|روي|عند|لفظ) ?ل?مسلم\b|مسلم ?شريف|(?<=[\s،,(])و ?مسلم\b|[(\[،,:] ?مسلم\b|\bمسلم ?[:)\]،,(]",
    "abudawud": r"اب[وي] ?داو?و?د\b",
    "tirmidhi": r"ترمذي",
    "nasai": r"نساي",
    "ibnmajah": r"ابن ?ماج[هت]",
    "malik": r"موطا",
    "darimi": r"دارمي",
    "ahmad": r"مسند ?(?:الامام ?|امام ?)?احمد|(?:رواه|اخرجه) ?(?:الامام ?)?احمد|احمد ?[)،,]",
    "shamail": r"شمايل",
    "riyadussalihin": r"رياض ?الصالحين",
    "bulugh": r"بلوغ ?المرام",
    "mishkat": r"مشك[اوي]{1,2}[هت]",
    "both": r"متفق ?عليه|الشيخان|شيخين|صحيحين",
}
_NAMED = re.compile("|".join(f"(?P<b_{k}>{v})" for k, v in _BOOKS.items()))
_SOURCE = re.compile(r"[\s(،,.․]*(?:رواه|رواہ|روا[هہ]|أخرجه|اخرجه|أخرجہ|اخرجہ|متفق ?علي[هہ])")
_NUMBER = re.compile(r"[^\d\n]{0,46}?(?:رقم(?: ?الحديث)?|حديث ?نمبر|حديث ?رقم|نمبر|الحديث|حديث) ?[:۔.\-]{0,2} ?(\d{1,5})(?!\d| ?/)|(?: ?شريف)? ?[:(،,] ?(\d{2,5}) ?[)\]]")
# Where the quotation around a match ends: at a sign, or where the Urdu goes on
_STOP = re.compile(
    r"[\n«»“”\"‘’()\[\]{}/۔]|\.(?=\s)|\s[-–]\s|[A-Za-z]{2,}|\S*[ٹڈڑںےپچگژ]\S*|(?<!\w)(?:کا|کی|سے|کو|اور|یہ|وہ|جو|کہ|کر|تھا|تھی|گا|گی|تو|بھی|جس|کیا|ایک|آپ|فرمایا|حضرت|ہی|ہو|ساتھ)(?!\w)"
)


def _among(a: np.ndarray, known: np.ndarray) -> np.ndarray:
    """Which of these numbers are in a sorted list."""
    return known[np.minimum(np.searchsorted(known, a), len(known) - 1)] == a if len(known) else np.zeros(len(a), bool)


@dataclass
class Quote:
    start: int  # where the quoted words are in the text
    end: int
    best: int  # the entry that has most of them
    shared: frozenset[str]  # the telling words in common
    whole: float  # how much of the narration that is
    share: float = 0.0  # and how much of the quotation
    rivals: list[int] = field(default_factory=list)  # the entries that have (nearly) the same words
    votes: dict[int, float] = field(default_factory=dict, repr=False)  # every entry with a good part of the same runs of words

    def enough(self, named: bool) -> bool:
        """Is this a quotation of that narration? `named`: a book is given for it, and the
        narration is in that book. Set by reading what comes out at every level."""
        n, share, whole = len(self.shared), self.share, self.whole
        if n >= 8:
            return share >= 0.25 or whole >= 0.2 if named else share >= 0.35 or whole >= 0.35
        if n >= 5:
            return share >= 0.4 or whole >= 0.4 if named else share >= 0.6 or whole >= 0.5 and share >= 0.35
        if n >= 3:
            return share >= 0.6 and whole >= 0.25 or whole >= 0.6 and share >= 0.4 if named else share >= 0.8 and whole >= 0.5
        return n == 2 and share >= 0.95 and whole >= 0.75


class Texts:
    """The Arabic of every entry, to be looked up by three words in a row."""

    def __init__(self, con: sqlite3.Connection, build: Path = BUILD) -> None:
        rows = con.execute("SELECT id, coll, num, text_ar, group_id, source_id, coalesce(flags, '') LIKE '%chain%' FROM hadith WHERE text_ar <> '' ORDER BY id").fetchall()
        sort = {c: k for k, (c,) in enumerate(con.execute("SELECT id FROM collections ORDER BY sort"))}
        self.ids = [r[0] for r in rows]
        place = {i: k for k, i in enumerate(self.ids)}
        self.coll = [r[1] for r in rows]
        self.num = [int(m[0]) if (m := re.match(r"\d+", r[2] or "")) else None for r in rows]
        self.ar = [r[3] for r in rows]
        self.group = [r[4] for r in rows]
        self.source = [place.get(r[5]) if r[5] else None for r in rows]
        self.note = np.array([bool(r[6]) for r in rows])  # "the same with another chain", and no more
        self.rank = [sort[c] for c in self.coll]
        lib = sqlite3.connect(f"file:{(build / 'library.db').as_posix()}?mode=ro", uri=True)
        names = Counter(w for (n,) in lib.execute("SELECT ar FROM rawi WHERE ar IS NOT NULL") for w in set(ar_norm(n).split()))
        self.names = {w for w, k in names.items() if k >= 3}
        self.tell = lru_cache(maxsize=400_000)(lambda w: "" if w in self.names else next(iter(telling(w)), ""))
        self.vocab: dict[str, int] = {}
        self.per, self.tells = [], []
        for c, text in zip(self.coll, self.ar):
            words = ar_compare_tokens(text)
            if c in REMARK and (k := f" {' '.join(words)} ".find(f" {REMARK[c]} ")) > 40:
                words = f" {' '.join(words)} "[:k].split()
            self.per.append(np.unique(self.threes(words, learn=True)))
            self.tells.append(frozenset(t for w in words if (t := self.tell(w))))
        grams, whose = np.concatenate(self.per), np.repeat(np.arange(len(rows)), [len(g) for g in self.per])
        order = np.argsort(grams, kind="stable")
        self.whose = whose[order]
        self.grams, self.first, self.times = np.unique(grams[order], return_index=True, return_counts=True)
        verses = [v.split("|")[2] for v in QURAN.read_text(encoding="utf-8").splitlines() if v.count("|") == 2]
        self.quran = np.unique(np.concatenate([self.threes(ar_norm(v).split(), learn=True) for v in verses]))
        seen = Counter(t for ts in self.tells for t in ts)
        self.rare = defaultdict(lambda: math.log(len(rows)), {t: math.log(len(rows) / n) for t, n in seen.items()})
        self.full = [self.weight(ts) or 1.0 for ts in self.tells]

    def threes(self, words: list[str], learn: bool = False) -> np.ndarray:
        """Every three words in a row as one number, -1 where a word is not known."""
        n = [self.vocab.setdefault(w, len(self.vocab)) if learn else self.vocab.get(w, -1) for w in words]
        a = np.array(n, np.int64)
        if len(a) < 3:
            return np.zeros(0, np.int64)
        return np.where((a[:-2] >= 0) & (a[1:-1] >= 0) & (a[2:] >= 0), a[:-2] << 40 | a[1:-1] << 20 | a[2:], -1)

    def weight(self, stems) -> float:
        return sum(self.rare[t] for t in stems)

    # --- finding what is quoted ---------------------------------------------

    def quotes(self, text: str) -> list[Quote]:
        words = ar_places(text)
        g = self.threes([w for *_, w in words])
        if len(g) < 2:
            return []
        at = np.minimum(np.searchsorted(self.grams, g), len(self.grams) - 1)
        known = (g >= 0) & (self.grams[at] == g)
        rare = np.flatnonzero(known & (self.times[at] <= COMMON) & ~_among(g, self.quran))
        out: list[Quote] = []
        for run in np.split(rare, np.flatnonzero(np.diff(rare) > 9) + 1):
            while len(run) >= 2:  # one after another, until nothing is left that a narration explains
                found = self._read(words, g, known, run, at)
                if found is None:
                    break
                a, b, quote = found
                quote.share = self._share(text, quote)
                out.append(quote)
                run = run[(run < a) | (run >= b)]
        return sorted(out, key=lambda q: q.start)

    def _read(self, words, g, known, run, at) -> tuple[int, int, Quote] | None:
        have = [self.whose[self.first[k] : self.first[k] + self.times[k]] for k in at[run]]
        who, where = np.unique(np.concatenate(have), return_inverse=True)
        votes = np.bincount(where, weights=np.repeat(1 / np.log2(1 + self.times[at[run]]), [len(h) for h in have]))
        votes[self.note[who]] = 0
        lo, hi = int(run[0]), int(run[-1]) + 1
        span, top, near = g[lo:hi], votes.max(), []
        for j in np.argsort(-votes, kind="stable")[:24].tolist():
            if votes[j] < 0.45 * top or votes[j] <= 0:
                break
            k = int(who[j])
            own = np.flatnonzero(known[lo:hi] & _among(span, self.per[k])) + lo
            piece = max(np.split(own, np.flatnonzero(np.diff(own) > 7) + 1), key=len)
            a, b = int(piece[0]), int(piece[-1]) + 1
            if ((run >= a) & (run < b)).any():
                shared = frozenset(t for p in piece.tolist() for w in words[p : p + 3] if (t := self.tell(w[2])))
                near.append((self.weight(shared), len(piece), k, a, b, shared))
        if not near:
            return None
        near.sort(key=lambda x: (-x[0], -x[1], self.source[x[2]] is not None, self.rank[x[2]], x[2]))
        score, n, k, a, b, shared = near[0]
        mine = votes[np.searchsorted(who, k)]
        q = Quote(words[a][0], words[min(b + 1, len(words) - 1)][1], k, shared, score / self.full[k])
        q.rivals = [x[2] for x in near if x[0] >= 0.86 * score and x[1] >= 0.6 * n]
        q.votes = {int(who[j]): float(votes[j]) for j in np.flatnonzero(votes >= 0.2 * mine)}
        return a, b, q

    def _share(self, text: str, q: Quote) -> float:
        """How much of the quotation is found in the narration. What is around the match, up to
        the next sign or to where the Urdu goes on, belongs to the quotation too."""
        left = max((m.end() for m in _STOP.finditer(text, max(0, q.start - 400), q.start)), default=max(0, q.start - 400))
        right = m.start() if (m := _STOP.search(text, q.end, q.end + 400)) else min(len(text), q.end + 400)
        there = {t for *_, w in ar_places(text[left:right]) if (t := self.tell(w))}
        have = self.weight(q.shared)
        return have / (have + self.weight(there - q.shared) or 1)

    def _named(self, text: str, q: Quote, before: int, after: int) -> dict[str, int | None]:
        """The books that are named for a quotation, just before it or after it, with the number
        where one is given."""
        out: dict[str, int | None] = {}
        told = list(_SOURCE.finditer(text, max(q.start, q.end - 120), q.end))  # Mishkat says "al-Tirmidhi transmitted it" in the same breath
        for piece in (text[max(before, q.start - 130) : q.start], text[told[-1].start() if told else q.end : min(after, q.end + 260)]):
            p = ar_plain(piece)
            for m in _NAMED.finditer(p):
                book = m.lastgroup[2:]
                number = _NUMBER.match(p, m.end())
                for one in ("bukhari", "muslim") if book == "both" else (book,):
                    out[one] = out.get(one) or (int(number[1] or number[2]) if number and book != "both" else None)
            for _, _, book, number in mentions(flat(piece)):  # an English fatwa with the Arabic in it
                if book:
                    out[book] = out.get(book) or number
        return out

    # --- deciding -------------------------------------------------------------

    def alike(self, a: int, b: int) -> bool:
        one = self.group[a] is not None and self.group[a] == self.group[b]
        return a == b or same(telling(self.ar[a]), telling(self.ar[b]), one)

    def link(self, text: str) -> list[tuple[int, int, dict[str, int | None], dict[int, int], float]]:
        """(start, end, the books named, {entry id: is its book named}, how much of the quotation
        is found there) for every quotation that can be placed."""
        likely = [q for q in self.quotes(text) if q.enough(True)]
        out: list[tuple] = []
        placed: dict[int, int] = {}
        for n, q in enumerate(likely):
            books = self._named(text, q, likely[n - 1].end if n else 0, likely[n + 1].start if n + 1 < len(likely) else len(text))
            hits: dict[int, int] = {}
            for book, number in books.items():
                fit = [(self.weight(s), self.num[k] == number and number is not None, votes, -k) for k, votes in q.votes.items() if self.coll[k] == book and (s := self.tells[k] & q.shared)]
                fit = [x for x in fit if x[0] >= 0.8 * self.weight(q.shared)]
                if fit:  # of two with the same telling words, the number says which, or else the rest of the wording
                    k = -max((x[1], x[2], x[3]) for x in fit if x[0] >= 0.95 * max(fit)[0])[2]
                    src = self.source[k]  # an anthology quotes it from there
                    if src is None:
                        hits[k] = 1
                    else:
                        hits.setdefault(src, int(self.coll[src] in books))
            if not q.enough(bool(hits)):
                continue
            if not hits:
                kinds: list[int] = []
                for k in q.rivals:
                    if not any(self.alike(k, j) for j in kinds):
                        kinds.append(k)
                if len(kinds) > 2:  # several narrations have these words, and nothing says which is meant
                    continue
                k = q.best if self.source[q.best] is None else self.source[q.best]
                hits[k] = int(self.coll[k] in books)
            start, end = self._all_of(text, q)
            if out and start < out[-1][1] and any(self.alike(k, j) for k in hits for j in placed):  # the other half of the same quotation
                if any(placed.values()) or not any(hits.values()):
                    continue
                start = min(start, out.pop()[0])
            placed = hits
            out.append((start, end, books, {self.ids[k]: named for k, named in sorted(hits.items(), key=lambda x: (-x[1], self.rank[x[0]]))}, q.share))
        return out

    def _all_of(self, text: str, q: Quote) -> tuple[int, int]:
        """The whole quotation, for the page: a few words before and after the match belong to it
        where it stands between two signs."""
        left = max((m.end() for m in _STOP.finditer(text, max(0, q.start - 90), q.start)), default=q.start)
        m = _STOP.search(text, q.end, q.end + 90)
        right = m.start() if m else q.end
        a = left + re.match(r"(?:[\s:.،,]|[\u0621-\u06d3](?![\u0610-\u06ed]))*", text[left : q.start]).end()  # nor is the letter of a file number
        b = max(q.end, q.end + len(text[q.end : right].rstrip(" :.،,\t")))
        a = min(a, q.start)
        if (told := list(_SOURCE.finditer(text, a + (b - a) // 2, b))):  # "al-Tirmidhi transmitted it" is not part of what is told
            b = told[-1].start()
        return a, b


# --- the fatwas -----------------------------------------------------------------

_texts: Texts | None = None


def _start() -> None:
    global _texts
    _texts = Texts(sqlite3.connect(f"file:{(BUILD / 'core.db').as_posix()}?mode=ro", uri=True))


def _part(some: list[tuple[int, str]]) -> list[tuple]:
    return [(i, *found) for i, text in some for found in _texts.link(text)]


def answers(con: sqlite3.Connection):
    """(fatwa, answer) for the bodies that quote in Arabic. Banuri Town's words are not in the
    built file, so they are read from the source and not kept."""
    yield from con.execute("SELECT id, answer FROM fatwa WHERE body='deoband' ORDER BY id")
    here = {n: i for i, n in con.execute("SELECT id, num FROM fatwa WHERE body='banuri'")}
    for r in rows("banuri_qa"):
        if (i := here.get(str(r["id"]))) is not None:
            yield i, r["answer"]


def tie(con: sqlite3.Connection, workers: int = 3) -> None:
    con.execute("DELETE FROM cites WHERE how='exact'")
    con.execute("DELETE FROM quote WHERE ar=1")
    own = {i for (i,) in con.execute("SELECT id FROM fatwa WHERE answer <> ''")}
    texts = list(answers(con))
    parts = [texts[a : a + 400] for a in range(0, len(texts), 400)]
    n = con.execute("SELECT coalesce(max(id), 0) FROM quote").fetchone()[0]
    text_of = {i: t for i, t in texts if i in own}
    with ProcessPoolExecutor(workers, initializer=_start) as pool:
        for part in pool.map(_part, parts):
            for i, start, end, books, hits, share in part:
                n += 1
                here = i in own
                words = " ".join(text_of[i][start:end].split()[:110]) if here else ""
                con.execute("INSERT INTO quote VALUES(?,?,?,?,?,1,'',?,1)", (n, i, start if here else 0, end if here else 0, json.dumps(list(books.items())), words))
                con.executemany("INSERT OR IGNORE INTO cites VALUES(?,?,?,?,'exact',?)", [(i, h, n, named, round(share, 3)) for h, named in hits.items()])
    con.commit()
    for b, lang, fatwas, places, links, named in con.execute(
        """SELECT f.body, f.lang, count(DISTINCT f.id), count(DISTINCT c.quote_id), count(*), sum(c.named) FROM cites c JOIN fatwa f ON f.id=c.fatwa_id WHERE c.how='exact' GROUP BY 1, 2"""):
        print(f"  {b} ({lang}), in Arabic word for word: {places} quotations in {fatwas} fatwas tied to a narration, {links} links, the book named in {named}")
