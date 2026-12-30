"""Whose numbers do fatwas print? This also checks the links without anybody's judgement.

A number leads somewhere only in the edition it was taken from. Two other editions are lined
up with the collections here by their Arabic words: Mustafa al-Bugha's al-Bukhari (7,124
hadith) and the electronic edition of the nine books, known as the al-Alamiyyah numbering
(al-Bukhari 7,008). Then every quotation in Islam Q&A that has one printed number and one
link is asked: does the number lead to that narration here, or in one of those editions?
The links were made without knowing either of them, so a yes from there is independent.

Changes nothing on the site. Run: python -m pipeline.editions (about a minute)"""

from __future__ import annotations

import csv
import json
import random
import re
import sqlite3
from collections import Counter, defaultdict

from app.text import ar_compare_tokens
from pipeline.fetch import GH, ITI, RAW, fetch
from pipeline.link import BUILD

NINE = f"{GH}/mhashim6/Open-Hadith-Data/master"
FILES = {
    "editions/bugha.txt": f"{ITI}/0275AH/HEAD/data/0256Bukhari/0256Bukhari.Sahih/0256Bukhari.Sahih.JK000110-ara1.completed",
    "editions/bukhari.csv": f"{NINE}/Sahih_Al-Bukhari/sahih_al-bukhari_ahadith.utf8.csv",
    "editions/muslim.csv": f"{NINE}/Sahih_Muslim/sahih_muslim_ahadith.utf8.csv",
    "editions/abudawud.csv": f"{NINE}/Sunan_Abu-Dawud/sunan_abu-dawud_ahadith.utf8.csv",
    "editions/tirmidhi.csv": f"{NINE}/Sunan_Al-Tirmidhi/sunan_al-tirmidhi_ahadith.utf8.csv",
    "editions/nasai.csv": f"{NINE}/Sunan_Al-Nasai/sunan_al-nasai_ahadith.utf8.csv",
    "editions/ibnmajah.csv": f"{NINE}/Sunan_Ibn-Maja/sunan_ibn-maja_ahadith.utf8.csv",
}
BOOKS = ("bukhari", "muslim", "abudawud", "tirmidhi", "nasai", "ibnmajah")


def threes(text: str) -> frozenset:
    w = ar_compare_tokens(text)
    return frozenset(zip(w, w[1:], w[2:])) or frozenset([tuple(w)])


def bugha() -> dict[int, str]:
    text = (RAW / "editions/bugha.txt").read_text(encoding="utf-8").partition("#META#Header#End#")[2]
    out: dict[int, str] = {}
    for line in re.sub(r"PageV\d+P\d+", "", text).replace("\n~~", " ").split("\n"):
        m = re.match(r"# (\d+) (.*)", line)
        if m and int(m[1]) == len(out) + 1:
            out[len(out) + 1] = m[2]
        elif out and line.startswith("# ") and not m:
            out[len(out)] += " " + line[2:]
    return out


def nine(book: str) -> dict[int, str]:
    csv.field_size_limit(10**8)
    with open(RAW / f"editions/{book}.csv", encoding="utf-8-sig", newline="") as f:
        return {int(r[0]): r[1] for r in csv.reader(f)}


def line_up(edition: dict[int, str], ours: dict[int, frozenset], rising: int) -> dict[int, int]:
    """Its numbers to ours: the best chain of matching texts in which the numbers rise together.
    `rising` is 0 where the other edition gives several numbers to one of ours."""
    where = defaultdict(list)
    for n, g in ours.items():
        for x in g:
            where[x].append(n)
    size = max(ours) + 1
    tree, pairs, back = [(0.0, -1)] * (size + 1), [], []  # tree: the best chain that ends at or below a number

    def ask(p: int) -> tuple[float, int]:
        best = (0.0, -1)
        while p > 0:
            best, p = max(best, tree[p]), p - (p & -p)
        return best

    for i in sorted(edition):
        g = threes(edition[i])
        near = Counter(n for x in g for n in where.get(x, ()) if len(where[x]) < 40)
        new = []
        for n, _ in near.most_common(8):
            both = len(g & ours[n])
            alike = 0.7 * both / min(len(g), len(ours[n])) + 0.3 * both / max(len(g), len(ours[n]))
            if alike >= 0.35:
                total, last = ask(n - rising)
                new.append((total + alike, len(pairs), n))
                pairs.append((i, n))
                back.append(last)
        for total, k, n in new:
            while n <= size:
                tree[n], n = max(tree[n], (total, k)), n + (n & -n)
    out, k = {}, ask(size)[1]
    while k >= 0:
        out[pairs[k][0]] = pairs[k][1]
        k = back[k]
    known = sorted(out)
    for a, b in zip(known, known[1:]):  # a gap is filled where both sides moved on by the same count
        if out[b] - out[a] == b - a:
            out.update({x: out[a] + x - a for x in range(a + 1, b)})
    return out


def main() -> None:
    for item in FILES.items():
        fetch(item)
    con = sqlite3.connect(f"file:{(BUILD / 'core.db').as_posix()}?mode=ro", uri=True)
    con.execute("ATTACH ? AS fx", (f"file:{(BUILD / 'fatwa.db').as_posix()}?mode=ro",))
    quotes = con.execute("SELECT q.id, q.books, substr(f.date, 1, 4) FROM fx.quote q JOIN fx.fatwa f ON f.id=q.fatwa_id WHERE f.body='islamqa'").fetchall()
    share = lambda n, of: f"{n:6} {n / of:6.1%}"  # noqa: E731
    print(f"{'':10}{'quotations':>12}{'here':>16}{'al-Bugha':>15}{'al-Alamiyyah':>17}{'none':>15}")
    for book in BOOKS:
        texts, number, group, at = defaultdict(list), {}, {}, defaultdict(set)
        for i, no, text, g in con.execute("SELECT id, num, text_ar, group_id FROM hadith WHERE coll=? ORDER BY id", (book,)):
            if m := re.match(r"\d+", no or ""):
                n = number[i] = int(m[0])
                texts[n].append(text or "")
                group[i] = g
                at[n].add(g)
        ours = {n: threes(" ".join(t)) for n, t in texts.items()}
        other = {"al-Alamiyyah": line_up(nine(book), ours, int(book != "muslim"))}
        if book == "bukhari":
            other = {"al-Bugha": line_up(bugha(), ours, 1), **other}
        linked = defaultdict(set)
        for q, h in con.execute("SELECT x.quote_id, x.hadith_id FROM fx.cites x JOIN hadith h ON h.id=x.hadith_id WHERE x.named=1 AND h.coll=?", (book,)):
            if h in number:
                linked[q].add(h)

        def leads(n: int | None, h: int) -> bool:
            return n is not None and (n == number[h] or group[h] in at.get(n, ()))

        def verdict(n: int, h: int) -> str:
            return "here" if leads(n, h) else next((e for e, to in other.items() if leads(to.get(n), h)), "none")

        cases = []
        for q, books, year in quotes:
            printed = {re.match(r"\d+", str(no))[0] for b, no, *_ in json.loads(books) if b == book and no}
            if len(printed) == 1 and len({number[h] for h in linked[q]}) == 1:
                cases.append((int(*printed), min(linked[q]), year))
        found = Counter(verdict(n, h) for n, h, _ in cases)
        print(f"{book:10}{len(cases):12}   {share(found['here'], len(cases))}  {share(found['al-Bugha'], len(cases)) if 'al-Bugha' in other else ' ' * 13}    {share(found['al-Alamiyyah'], len(cases))}  {share(found['none'], len(cases))}", flush=True)
        if book != "bukhari":
            continue
        print(f"{'':10}lined up by their words: " + ", ".join(f"{len(to)} numbers of {e}" for e, to in other.items()) + f"; al-Bugha's 4051 is {other['al-Bugha'].get(4051)} here")
        for a, b in ((1998, 1999), (2000, 2005), (2006, 2012), (2013, 2026)):
            some = Counter(verdict(n, h) for n, h, y in cases if y and a <= int(y) <= b)
            print(f"{'':10}{a} to {b}: " + ", ".join(f"{e} {some[e] / some.total():.0%}" for e in ("here", "al-Bugha", "al-Alamiyyah", "none")) + f" of {some.total()}")
        missed, rng = [(n, h) for n, h, _ in cases if verdict(n, h) != "here"], random.Random(1)
        chance = []
        for _ in range(20):
            mixed = rng.sample([h for _, h in missed], len(missed))
            chance.append(sum(verdict(n, h) in other for (n, _), h in zip(missed, mixed)) / len(missed))
        print(f"{'':10}by chance, with the narrations shuffled, the two would explain {sum(chance) / len(chance):.1%} of the {len(missed)} that miss here")


if __name__ == "__main__":
    main()
