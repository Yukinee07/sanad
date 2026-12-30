"""Decide which narration a citation in a fatwa is.

The number a fatwa prints is a hint, not proof: three in ten of the al-Bukhari numbers in
Islam Q&A lead elsewhere, because they follow another edition. So every link rests on the
wording. Two readings of it are used here (what a fatwa quotes in Arabic is compared
directly, in pipeline/arabic.py):

  Arabic   Islam Q&A publishes most fatwas in Arabic too. There the narration is
           quoted in its own words, which are compared with ours three by three.
  English  Translations differ in nearly every word, so closeness in meaning and
           shared telling words are weighed together. The weights were fitted on
           citations already settled in Arabic, and measured on others of them.
"""

from __future__ import annotations

import json
import math
import re
import sqlite3
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np

from app.same import same, telling
from app.text import ar_compare_tokens, teller
from pipeline.arabic import tie
from pipeline.citations import Citation, flat
from pipeline.fatwas import rows

ROOT = Path(__file__).resolve().parent.parent
BUILD = ROOT / "data" / "build"
MODEL = Path(__file__).with_name("link.json")
_DIGITS = {ord(a): b for a, b in zip("٠١٢٣٤٥٦٧٨٩", "0123456789")}
_AR_BOOK = {"bukhari": "البخاري", "muslim": "مسلم", "tirmidhi": "الترمذي", "abudawud": "داود", "nasai": "النسا[ئي]ي?", "ibnmajah": "ماج[هة]", "ahmad": "أحمد|احمد|المسند", "malik": "الموطأ|الموطا|مالك"}
_ENDS = re.compile(r"(?:ingly|edly|ings|ing|ied|ies|eth|est|ed|es|ly|s)$")


def quoted_words(c: Citation) -> str:
    """What is compared, and turned into a vector."""
    return " ".join(re.sub(r"\s+", " ", c.text).split()[:110])


class _Stems(dict):
    """Words brought closer together: "Allaah" is "allah", "fasting" is "fast"."""

    def __missing__(self, word: str) -> str:
        w = word.replace("'", "").replace("aa", "a").replace("ee", "i").replace("oo", "u")
        self[word] = (_ENDS.sub("", w) if len(w) > 4 else w)[:7]
        return self[word]


_STEM = _Stems()
_WORD = re.compile(r"[a-z']{2,}")


def stems(s: str) -> list[str]:
    return [_STEM[w] for w in _WORD.findall(flat(s))]


_COUNTS = {w: n for n, ws in enumerate("one once|two twice both|three thrice|four|five|six|seven|eight|nine|ten|eleven|twelve|thirteen|fourteen|fifteen|twenty|thirty|forty|fifty|sixty|seventy|eighty|ninety|hundred|thousand".split("|"), 1) for w in ws.split()}


def counts(s: str) -> set[int]:
    """Things that are counted. "Three are the signs of a hypocrite" is not "four characteristics"."""
    return {_COUNTS[w] for w in re.findall(r"[a-z]+", flat(s)) if w in _COUNTS} - {1}


def plain_name(s: str) -> str:
    """"Abu Hurayrah" and "Abu Huraira", "‘Aa’ishah" and "Aisha" become one."""
    s = re.sub(r"[^a-z ]+", " ", flat(s).replace("'", "").replace("-", " "))
    s = s.replace("aa", "a").replace("ee", "i").replace("oo", "u").replace("y", "i").replace("ii", "i").replace("dh", "d").replace("th", "t")
    s = re.sub(r"\b(?:bin|b)\b", "ibn", s)
    s = re.sub(r"\b(?:al|as|an|ar|ad|at|az|ash)\b", " ", s)
    return re.sub(r"\s+", " ", re.sub(r"(?<=[a-z]{3})h\b", "", s)).strip()


_NO_NAME = frozenset("the prophet messenger allah apostle that who his her from father mother wife son daughter man woman and said also this narrated reported it he she they we i".split())


class Tellers:
    """The Companions, by the names under which the translations introduce them."""

    def __init__(self, narrators: list[str]) -> None:
        n: Counter = Counter()
        for s in narrators:
            if t := teller(s, ""):
                n[plain_name(re.sub(r"\(.*?\)", " ", t))] += 1
        names = [w for w, k in n.items() if k >= 8 and len(w) > 3 and not set(w.split()) & _NO_NAME]
        self.rx = re.compile(r"\b(?:" + "|".join(sorted(names, key=lambda w: (-len(w), w))) + r")\b")

    def __call__(self, s: str) -> frozenset[str]:
        return frozenset(self.rx.findall(plain_name(s)))


class Narrations:
    """The entries of the collections, by number, by Arabic wording and by English words."""

    def __init__(self, con: sqlite3.Connection) -> None:
        rows = con.execute("SELECT id, coll, num, slug, text_en, text_ar, group_id, narrator, coalesce(flags, '') LIKE '%chain%' FROM hadith ORDER BY id").fetchall()
        self.coll = {r[0]: r[1] for r in rows}
        self.slug = {r[0]: r[3] for r in rows}
        self.group = {r[0]: r[6] for r in rows}
        self.ar = {r[0]: r[5] for r in rows}
        self.only_chain = {r[0] for r in rows if r[8]}  # "a hadith like this was also transmitted by ..." and no more
        self.by_num: dict[tuple[str, int], list[int]] = defaultdict(list)
        for i, coll, num, *_ in rows:
            if m := re.match(r"\d+(?![\d/])", num or ""):
                self.by_num[coll, int(m[0])].append(i)
        self.words = {r[0]: stems(r[4]) for r in rows if r[4]}
        self.en = {r[0]: r[4] for r in rows if r[4]}
        self.counts = {i: counts(t) for i, t in self.en.items()}
        self.tellers = Tellers([r[7] for r in rows if r[7]])
        self.told_by = {r[0]: self.tellers(f"{r[7] or ''} . {' '.join(r[4].split()[:14])}") for r in rows if r[4]}
        df = Counter(w for ws in self.words.values() for w in set(ws))
        self.rarest = math.log(len(self.words))
        self.rare = {w: math.log(len(self.words) / n) for w, n in df.items()}
        # Arabic: every three words in a row, as one number
        self.vocab: dict[str, int] = {}
        ids, owner, grams = [], [], []
        for r in rows:
            g = self.threes(ar_compare_tokens(r[5] or ""), learn=True)
            owner.append(np.full(len(g), len(ids), np.int32))
            grams.append(g)
            ids.append(r[0])
        order = np.argsort(np.concatenate(grams), kind="stable")
        self.grams, self.owner = np.concatenate(grams)[order], np.concatenate(owner)[order]
        self.ids, self.size = np.array(ids), np.array([len(g) for g in grams])
        self.place = {i: k for k, i in enumerate(ids)}
        self.colls = np.array([self.coll[i] for i in ids])

    def threes(self, tokens: list[str], learn: bool = False) -> np.ndarray:
        n = [self.vocab.setdefault(w, len(self.vocab)) if learn else self.vocab.get(w, -1) for w in tokens]
        a = np.array(n, np.int64)
        if len(a) < 3:
            return np.zeros(0, np.int64)
        known = (a[:-2] >= 0) & (a[1:-1] >= 0) & (a[2:] >= 0)
        return np.unique((a[:-2] << 40 | a[1:-1] << 20 | a[2:])[known])

    def shared(self, threes: np.ndarray) -> np.ndarray:
        """For every entry: how many runs of three words it has in common with a text."""
        a, b = np.searchsorted(self.grams, threes, "left"), np.searchsorted(self.grams, threes, "right")
        hits = [self.owner[p:q] for p, q in zip(a, b) if q > p]
        return np.bincount(np.concatenate(hits), minlength=len(self.ids)) if hits else np.zeros(len(self.ids), int)

    def cover(self, quote: list[str], i: int) -> tuple[float, float]:
        """(how much of the quotation is found close together in the narration, how much
        of the narration is in the quotation), rare words counting for more."""
        text, qs = self.words[i], set(quote)
        weight = {w: self.rare.get(w, self.rarest) for w in qs}
        window, seen, now, best = int(len(quote) * 1.6) + 12, Counter(), 0.0, 0.0
        for k, w in enumerate(text):
            if w in qs:
                seen[w] += 1
                now += weight[w] if seen[w] == 1 else 0
            if k >= window and (old := text[k - window]) in qs:
                seen[old] -= 1
                now -= weight[old] if seen[old] == 0 else 0
            best = max(best, now)
        own = set(text)
        return best / (sum(weight.values()) or 1), sum(self.rare[w] for w in own & qs) / (sum(self.rare[w] for w in own) or 1)


class Arabic:
    """The Arabic edition of a fatwa of Islam Q&A."""

    def __init__(self, text: str) -> None:
        self.text = re.sub("[\u064b-\u0652\u0670\u0640]", "", text).translate(_DIGITS)

    def around(self, book: str, num: int, reach: int = 700) -> list[str]:
        """What stands around each place where this book and number are named."""
        if book not in _AR_BOOK:
            return []
        return [self.text[max(0, m.start() - reach) : m.end() + reach] for m in re.finditer(rf"(?:{_AR_BOOK[book]})[^\d]{{0,40}}{num}(?!\d)", self.text)]


class Reading:
    """One quotation, ready to be held against narrations."""

    def __init__(self, n: Narrations, words: str, intro: str) -> None:
        self.n, self.stems, self.counts = n, stems(words), counts(words)
        named = n.tellers.rx.findall(plain_name(intro[-150:]))  # the one named last leads up to it
        self.tellers = frozenset(named[-1:])

    def who(self, i: int) -> float:
        """1: the same Companion is named for both. -1: another one. 0: one of them names nobody."""
        told = self.n.told_by[i]
        return 0.0 if not told or not self.tellers else 1.0 if told & self.tellers else -1.0

    def features(self, i: int, close: float) -> list[float]:
        a, b = self.n.cover(self.stems, i)
        long = math.log(max(len(self.stems), 2))
        return [close, a, b, close * a, a * long, long, self.who(i), float(bool(self.counts - self.n.counts[i]))]

    def need(self, i: int, named: bool, quoted: bool) -> float:
        """How sure one has to be. Set by reading some three hundred pairs at every level: of the
        full quotations judged at 0.3 to 0.6 more than nine in ten were right, and what went
        wrong was a phrase of a few words, a deed retold, or another Companion's report."""
        n = len(self.stems)
        if n < 5 or n < 10 and not quoted:
            return 0.85 if named else 2.0
        if n < 8:
            return 0.6 if named else 0.9
        if self.who(i) < 0:
            return 0.6 if named else 0.85
        return (0.3 if quoted else 0.35) if named else 0.6


class Judge:
    """How likely it is that a quotation and a narration are the same hadith."""

    def __init__(self) -> None:
        m = json.loads(MODEL.read_text())
        self.w, self.b = np.array(m["w"]), m["b"]
        self.number = m["number"]

    def __call__(self, rows: list[list[float]]) -> np.ndarray:
        return 1 / (1 + np.exp(-(np.array(rows) @ self.w + self.b)))


def vectors() -> tuple[dict[int, np.ndarray], np.ndarray, np.ndarray]:
    """(quotation -> its vector, the vector of every passage of the narrations, whose it is)"""
    ids, vec = np.load(BUILD / "vec_cited_ids.npy"), np.load(BUILD / "vec_cited.npy")
    return dict(zip(ids.tolist(), vec)), np.load(BUILD / "vec_english.npy").astype(np.float32), np.load(BUILD / "vec_english_ids.npy")


class Linker:
    def __init__(self) -> None:
        self.con = sqlite3.connect(f"file:{(BUILD / 'core.db').as_posix()}?mode=ro", uri=True)
        self.con.execute(f"ATTACH 'file:{(BUILD / 'fatwa.db').as_posix()}?mode=ro' AS fx")
        self.n = Narrations(self.con)
        self.judge = Judge()
        self.quote, self.passage, self.owner = vectors()
        starts = np.flatnonzero(np.r_[True, self.owner[1:] != self.owner[:-1]])
        self.rows = {int(self.owner[a]): slice(a, b) for a, b in zip(starts, np.r_[starts[1:], len(self.owner)]) if int(self.owner[a]) not in self.n.only_chain}
        colls = np.array([self.n.coll[i] if i in self.rows else "-" for i in self.owner.tolist()])
        self.pool = {b: np.flatnonzero(colls == b) for b in set(colls.tolist()) - {"-"}} | {"": np.flatnonzero(colls != "-")}
        self.tell: dict[int, frozenset] = {}
        self.members: dict[tuple[int, str], list[int]] = defaultdict(list)
        for i in self.rows:
            if self.n.group[i] is not None:
                self.members[self.n.group[i], self.n.coll[i]].append(i)
        # runs of three words that hundreds of narrations share prove nothing
        _, where, times = np.unique(self.n.grams, return_index=True, return_counts=True)
        self.telling_grams = self.n.grams[where[times <= 250]]

    def alike(self, a: int, b: int) -> bool:
        for i in (a, b):
            if i not in self.tell:
                self.tell[i] = telling(self.n.ar[i])
        one = self.n.group[a] is not None and self.n.group[a] == self.n.group[b]
        return a == b or one or same(self.tell[a], self.tell[b], one)

    def twin(self, i: int, book: str) -> int | None:
        """The same narration in another book, by its Arabic words. al-Bukhari's translator and
        Muslim's can differ so much that only one of them is recognised in a quotation."""
        n, group = self.n, self.n.group[i]
        if group is None:
            return None
        mine, best = n.threes(ar_compare_tokens(n.ar[i])), (0.0, 0)
        for j in self.members.get((group, book), []):
            theirs = n.threes(ar_compare_tokens(n.ar[j]))
            k = len(np.intersect1d(mine, theirs, assume_unique=True)) / max(1, min(len(mine), len(theirs)))
            if k >= 0.3 and self.told_alike(i, j):
                best = max(best, (k, -j))
        return -best[1] or None

    def told_alike(self, a: int, b: int) -> bool:
        for i in (a, b):
            if i not in self.tell:
                self.tell[i] = telling(self.n.ar[i])
        return same(self.tell[a], self.tell[b], True)

    def fatwa(self, quotes: list[tuple], close: np.ndarray, arabic: str | None) -> list[tuple]:
        """quotes: (id, start, end, quoted, books, intro, words). close: how close each is to every passage.
        Returns (narration, quotation, is the book named, on what grounds, how sure)."""
        n, out = self.n, []
        told = np.zeros(len(n.ids), int)
        if arabic:
            grams = n.threes(ar_compare_tokens(Arabic(arabic).text))
            at = np.minimum(np.searchsorted(self.telling_grams, grams), len(self.telling_grams) - 1)
            told = n.shared(grams[self.telling_grams[at] == grams])
        reading = [Reading(n, q[6], q[5]) for q in quotes]
        judged: list[dict[int, float]] = []
        for k, (*_, books, _, _) in enumerate(quotes):
            named = {b for b, *_ in books if b in self.pool}
            cand: set[int] = {i for b, no, *_ in books if no for i in n.by_num.get((b, no), []) if i in self.rows}
            for b in named or {""}:
                at = self.pool[b]
                cand.update(self.owner[at[np.argpartition(-close[at, k], 12)[:12]]].tolist())
            judged.append(self.weigh(reading[k], sorted(cand), close[:, k]))
        near = lambda k, x, y: [j for j, q in enumerate(quotes) if q[2] > x - 900 and q[1] < y + 900 and j != k]  # noqa: E731
        for k, (qid, _, _, quoted, books, _, _) in enumerate(quotes):
            p, r, got = judged[k], reading[k], False
            named = list(dict.fromkeys(b for b, *_ in books if b in self.pool))
            tops = {b: max(((v, -i) for i, v in p.items() if n.coll[i] == b), default=(0.0, 0)) for b in named}
            lost = []
            for b in named:
                hit = None
                for no, x, y in [(no, x, y) for bk, no, x, y in books if bk == b and no]:
                    here = [i for i in n.by_num.get((b, no), []) if i in self.rows]
                    best = max(here, key=lambda i: (p.get(i, 0.0), -i), default=None)
                    if best is None:
                        continue
                    v, top = tops[b][0], -tops[b][1]  # of two reports in nearly the same words, the number says which
                    if p[best] >= self.judge.number or p[best] >= 0.08 and (told[n.place[best]] >= 5 or v >= 0.3 and self.alike(best, top)):
                        hit = (best, "number", p[best])
                    else:  # the number may belong to the quotation before or after
                        for j in near(k, x, y):
                            v = self.weigh(reading[j], here, close[:, j])
                            w = max(here, key=lambda i: (v[i], -i))
                            if v[w] >= 0.5 and v[w] >= max((judged[j][i] for i in judged[j] if n.coll[i] == b), default=0.0) - 0.05:
                                out.append((w, quotes[j][0], 1, "number", v[w]))
                                break
                if hit is None:
                    v, i = tops[b][0], -tops[b][1]
                    if i:  # two books named for one quotation should give the same narration
                        others = [c for c in named if c != b and tops[c][0] >= 0.15]
                        fair = r.who(i) >= 0 and len(r.stems) >= (8 if quoted else 10)
                        agree = v >= 0.15 and fair and any(self.alike(i, -tops[c][1]) for c in others)
                        seen = v >= 0.12 and fair and told[n.place[i]] >= 6
                        need = r.need(i, True, quoted)
                        if v >= (max(need, 0.6) if others and not agree else need) or agree or seen:
                            hit = (i, "arabic" if seen and v < 0.3 else "words", v)
                if hit:
                    out.append((hit[0], qid, 1, hit[1], hit[2]))
                    got = True
                else:
                    lost.append(b)
            sure = max(((x[4], x[0]) for x in out if x[1] == qid and x[4] >= 0.5), default=None)
            if not got:  # no book is named, or none that has it: the same words elsewhere
                if named:
                    at = self.pool[""]
                    at = at[np.argpartition(-close[at, k], 14)[:14]]
                    p = self.weigh(r, sorted(set(self.owner[at].tolist())), close[:, k])
                v, i = max(((v, -i) for i, v in p.items()), default=(0.0, 0))
                if i and (v >= r.need(-i, False, quoted) or v >= 0.3 and r.who(-i) >= 0 and quoted and told[n.place[-i]] >= 7):
                    free = (-i, qid, 0, "words" if v >= r.need(-i, False, quoted) else "arabic", v)
                    twins = [(b, t) for b in lost if (t := self.twin(-i, b))]
                    out += [(t, qid, 1, "twin", v) for _, t in twins] or [free]
            elif sure:
                out += [(t, qid, 1, "twin", sure[0]) for b in lost if (t := self.twin(sure[1], b))]
        best: dict[tuple[int, int], tuple] = {}
        for x in out:
            key = (x[0], x[1])
            if key not in best or x[2:] > best[key][2:]:
                best[key] = x
        return list(best.values())

    def weigh(self, r: Reading, ids: list[int], close: np.ndarray) -> dict[int, float]:
        if not ids or not r.stems:
            return {}
        return dict(zip(ids, self.judge([r.features(i, float(close[self.rows[i]].max())) for i in ids]).tolist()))

    def run(self, fatwas: list[int]) -> list[tuple]:
        marks = ",".join(map(str, fatwas))
        per: dict[int, list] = defaultdict(list)
        for f, *q, books, intro, words in self.con.execute(f"SELECT fatwa_id, id, start, end, quoted, books, intro, words FROM fx.quote WHERE ar=0 AND fatwa_id IN ({marks}) ORDER BY id"):
            per[f].append((*q, json.loads(books), intro, words))
        flat_list = [(f, q) for f in per for q in per[f]]
        if not flat_list:
            return []
        close = self.passage @ np.stack([self.quote[q[0]] for _, q in flat_list]).astype(np.float32).T
        out, at = [], 0
        for f, qs in per.items():
            out += [(f, *x) for x in self.fatwa(qs, close[:, at : at + len(qs)], self.arabic.get(f))]
            at += len(qs)
        return out

    arabic: dict[int, str] = {}


_linker: Linker | None = None


def _start(arabic: dict[int, str]) -> None:
    global _linker
    _linker = Linker()
    _linker.arabic = arabic


def _part(fatwas: list[int]) -> list[tuple]:
    return _linker.run(fatwas)


def main() -> None:
    con = sqlite3.connect(BUILD / "fatwa.db")
    ids = [r[0] for r in con.execute("SELECT DISTINCT fatwa_id FROM quote WHERE ar=0 ORDER BY 1")]
    num = {n: i for i, n in con.execute("SELECT id, num FROM fatwa WHERE body='islamqa'")}
    arabic = {num[r["id"]]: r["answer"] for r in rows("islamqainfoar_qa") if r["id"] in num}
    parts = [ids[a : a + 250] for a in range(0, len(ids), 250)]
    with ProcessPoolExecutor(3, initializer=_start, initargs=(arabic,)) as pool:
        found = [x for part in pool.map(_part, parts) for x in part]
    con.execute("DELETE FROM cites WHERE how<>'exact'")
    con.executemany("INSERT INTO cites(fatwa_id, hadith_id, quote_id, named, how, sure) VALUES(?,?,?,?,?,?)", [(f, h, q, named, how, round(p, 3)) for f, h, q, named, how, p in found])
    con.commit()
    print(f"{len(found)} citations tied to a narration, in {len({x[0] for x in found})} fatwas; {len({x[1] for x in found})} narrations are cited")
    for b, *r in con.execute("""SELECT f.body, count(DISTINCT q.id), count(DISTINCT c.quote_id), sum(c.how='number'), sum(c.how='words' AND c.named), sum(c.how='arabic'), sum(c.how='twin'), sum(c.named=0)
                                FROM quote q JOIN fatwa f ON f.id=q.fatwa_id LEFT JOIN cites c ON c.quote_id=q.id WHERE q.ar=0 GROUP BY 1"""):
        print(f"  {b}: {r[1]} of {r[0]} places; by number and words {r[2]}, by words in the named book {r[3]}, by the Arabic edition {r[4]}, through the same Arabic elsewhere {r[5]}, book not named {r[6]}")
    tie(con)
    con.execute("UPDATE body SET cites=(SELECT count(DISTINCT c.fatwa_id) FROM cites c JOIN fatwa f ON f.id=c.fatwa_id WHERE f.body=body.id)")
    con.commit()


if __name__ == "__main__":
    main()
