"""Find where a fatwa quotes a hadith, and which books it names for it.

    The Prophet said: "Whoever keeps a dog ..." [Al-Bukhari and Muslim]
    Al-Bukhaari (1234) and Muslim (567) narrated from Abu Hurayrah that ...: "..."

gives a Citation: the words that are quoted, the books, and the numbers where the
fatwa gives them. Which narration that is, is decided in pipeline/link.py.
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass, field

class _Flat(dict):
    """What each letter becomes, worked out the first time it is met."""

    def __missing__(self, o: int) -> str:
        c = {"\u2018": "'", "\u2019": "'", "\u02bb": "'", "\u02bc": "'", "\u02be": "'", "\u02bf": "'", "`": "'", "\u00b4": "'", "\u2013": "-", "\u2014": "-"}.get(chr(o), chr(o))
        if ord(c) > 127 and c not in "\u201c\u201d":
            c = next((x for x in unicodedata.normalize("NFKD", c) if not unicodedata.combining(x)), " ")
            c = c if ord(c) < 128 else " "
        self[o] = c.lower()
        return self[o]


_FLAT = _Flat()


def flat(s: str) -> str:
    """Lower case without accents, letter for letter, so that places in it are places in `s`."""
    return s.translate(_FLAT)


_AL = r"(?:a[lnt][- ]?)?"
_BOOKS = {
    "adab": rf"{_AL}adab[- ]{_AL}mufrad",
    "bukhari": rf"{_AL}bukh?aa?r(?:ii?|y|ee)",
    "muslim": r"muslim",
    "abudawud": r"ab[iu]o?[- ]da{1,2}'?w?[uo]{1,2}d",
    "tirmidhi": rf"{_AL}t[iu]rm[iy](?:dh|th|zh|z|d)(?:ii?|ee|y)",
    "nasai": rf"{_AL}n[ai]s+a{{1,2}}'?(?:ii?|ee|y)",
    "ibnmajah": r"ibn[- ]ma{1,2}j[ae]h?",
    "malik": rf"{_AL}mu'?wat+a{{1,2}}'?",
    "darimi": rf"{_AL}d+a{{1,2}}rim(?:i|ee)",
    "ahmad": r"(?:musnad (?:of )?)?(?:imam )?ahma?e?d",
    "": rf"{_AL}(?:bayhaqi|bayhaqee|tabara{{1,2}}n(?:i|ee)|ha{{1,2}}kim|daraqutni|daaraqutni|bazza{{1,2}}r|dhahabi|suyuti)|ibn (?:hibba{{1,2}}n|khuzaymah?|abi shaybah|abi'?d-?dunya)|abu ya'?la|abd (?:al|ur|ar)-razza{{1,2}}q",
}
_NAME = re.compile("|".join(rf"(?P<b{k}>\b{v})" for k, v in enumerate(_BOOKS.values())) + r"\b(?!-)")
_IDS = list(_BOOKS)
_NUMBER = re.compile(
    r"(?:'s?)?(?:[ ,]*(?:\(?may allah[^)]{0,40}\)|\(r[^)]{0,14}\)))?(?:,? ?(?:in|from|with) (?:his |al-|as-|the |kitab |baab |book |chapter )?[a-z' -]{0,42}?)?[ ,:;(\[]*(?:(?:hadith|hadeeth|ahadith|number|nos?\b\.?|#|h\.)[ .:#]*)*(\d{1,5})(?![\d/:]| ?/| ?ah\b| ?a\.h)"
)
_CITED_BY = re.compile(
    r"(?:(?:narrated|reported|recorded|related|collected|transmitted|agreed upon|agreed|cited|quoted|mentioned|found|source[ds]?|see|reference|classed as [a-z]+|authenticated|verified)\b[ :]{0,3}(?:also |it |this ){0,3}(?:(?:by|in|upon by|upon|from)\b)?|[\[(])[ :]{0,3}(?:(?:both|the|two|imams?|shaykhs?|scholars|it|by|in|and|sahih|saheeh|sunan|jami'?|musnad|books? of|authors of|compilers|collections? of|a[lnt]-?)[ :]{1,3})*$"
)
_NARRATES = re.compile(r"^[\s\d()\[\],;:.#no-]*(?:'s?)?(?:from\b[^\"\u201c\[]{0,240}?\b(?:said|says|saying|that|asked|told|used to|forbade|would)\b|[^\"\u201c.\[]{0,70}?\b(?:narrate[sd]?|report(?:s|ed)?|record(?:s|ed)?|relate[sd]?|transmit(?:s|ted)?|collect(?:s|ed)|mention(?:s|ed)|has|have|there is|it (?:is|was)|we (?:read|find))\b)")
_THEN_QUOTE = re.compile(r"^[\s\d()\]no.]*(?:[a-z ,'-]{0,40})[:,]\s*[\"\u201c]")
_QURAN = re.compile(r"^[\s.,;)\]]{0,6}[\[({]+[^\[\](){}]{0,60}?\d{1,3} ?[:/, ]+ ?\d{1,3}|^[\s.,;)\]]{0,6}[\[({]+ ?(?:qur'?an|soo?rat|surah|soorah|al-[a-z']+ ?:|aal)")
_ALLAH_SAYS = re.compile(r"\b(?:allaa?h|god|almighty|lord)\b[^.\"\u201c]{0,60}\b(?:says?|said|states?|stated|commands?|commanded|revealed)\b[^.\"\u201c]{0,50}$|\b(?:verse|ayah|aayah|quran|qur'an)\b[^.\"\u201c]{0,60}$")
_HE_SAID = re.compile(r"\b(?:prophet|messenger|apostle|hadith|hadeeth|ahadith|ahaadeeth|narrated|reported|narration|companion|he, |she said|authority of)\b")


@dataclass
class Citation:
    start: int  # where the quoted words are in the answer
    end: int
    text: str
    books: list[tuple[str, int | None, int, int]] = field(default_factory=list)  # ("bukhari", 1234, where it is named); "" is a book that is not among the 17
    quoted: bool = True  # in quotation marks; if not, it is the sentence before the source
    intro: str = ""  # the words that lead up to it, which often name the Companion


def quotations(s: str) -> list[tuple[int, int]]:
    """What stands between double quotation marks, outermost marks only."""
    out: list[tuple[int, int]] = []
    open_at: int | None = None
    curly = 0
    for i, c in enumerate(s):
        if c == "\u201c":
            if curly == 0:
                open_at = i + 1
            curly += 1
            if curly > 2:  # a mark was never closed
                open_at, curly = i + 1, 1
        elif c == "\u201d" and curly:
            curly -= 1
            if curly == 0 and open_at is not None:
                out.append((open_at, i))
                open_at = None
        elif c == "\n" and curly and s[i : i + 2] == "\n\n" and i - (open_at or 0) > 2500:
            open_at, curly = None, 0
    # straight marks do not say which way they face: what is around them does
    at = None
    for m in re.finditer(r'"', s):
        i = m.start()
        left, right = s[i - 1 : i] if i else " ", s[i + 1 : i + 2] or " "
        opens = (left.isspace() or left in "([:-'") and not right.isspace()
        closes = not left.isspace() and (right.isspace() or right in ").,;:]'!?-[(")
        if at is None:
            at = i + 1 if opens or not closes else None
        elif closes or not opens:
            out.append((at, i))
            at = None
        else:
            at = i + 1
    return sorted((a, b) for a, b in out if len(s[a:b].split()) >= 3)


def mentions(f: str) -> list[tuple[int, int, str, int | None]]:
    """(start, end, book, number) for every place where a book of hadith is named as a source."""
    out = []
    for m in _NAME.finditer(f):
        book = _IDS[int(m.lastgroup[1:])]
        before, after = f[max(0, m.start() - 26) : m.start()], f[m.end() : m.end() + 40]
        if book == "muslim":
            if not re.search(r"(?:\b(?:by|and|in|of|from|imam|sahih|saheeh|saheeh|both|as|also)|[,;\[(&/:.])\s*$", before) or re.search(r"\b(?:every|fellow|non|good|being|for)[ -]$", before):
                continue
            if not re.match(r"\s*(?:$|[,;:)\].(\"&/]|(?:and|in|no|nos|hadith|hadeeth|narrate[sd]?|report(?:s|ed)|record(?:s|ed)|relate[sd]|also|from|with|that|has|via|on)\b|\d)", after):
                continue
        if book == "ahmad" and not (re.search(r"(?:\b(?:by|and|both)|[,;\[(&/])\s*$", before) and re.match(r"\s*(?:[,;)\].(]|(?:and|no|in his|in al-?musnad|narrate[sd]?|report(?:s|ed)|record(?:s|ed)|with)\b|\d)", after) or "musnad" in m[0]):
            continue
        n = _NUMBER.match(f, m.end())
        end = n.end() if n else m.end()
        out.append((m.start(), end, book, int(n[1]) if n else None))
    return out


def clusters(f: str) -> list[list[tuple[int, int, str, int | None]]]:
    """Books named in one breath: "Narrated by al-Bukhaari (1), Muslim (2) and Ahmad"."""
    out: list[list] = []
    for m in mentions(f):
        if out:
            gap = f[out[-1][-1][1] : m[0]]
            if len(gap) <= 60 and not re.search(r"[\"\u201c\u201d]|[.!?]\s+(?!.{0,12}$)|\n\n", gap):
                out[-1].append(m)
                continue
        out.append([m])
    return [c for c in out if any(b for _, _, b, _ in c) or len(c)]


def citations(answer: str) -> list[Citation]:
    f = flat(answer)
    quotes = quotations(answer)
    short = lambda a, b: re.sub(r"\s+", " ", f[a:b])  # noqa: E731  Arabic leaves long gaps behind
    out: list[Citation] = []
    taken: dict[tuple[int, int], Citation] = {}

    def cite(a: int, b: int, books, quoted: bool) -> None:
        old = taken.get((a, b))
        if old:
            old.books += [x for x in books if x not in old.books]
            return
        c = Citation(a, b, answer[a:b].strip(), list(books), quoted, answer[max(0, a - 260) : a])
        taken[a, b] = c
        out.append(c)

    groups = clusters(f)
    for k, g in enumerate(groups):
        s, e = g[0][0], g[-1][1]
        books = [(b, n, x, y) for x, y, b, n in g]
        prev_end = groups[k - 1][-1][1] if k else 0
        next_start = groups[k + 1][0][0] if k + 1 < len(groups) else len(f)
        inside = next(((a, b) for a, b in quotes if a <= s and e <= b), None)  # named within a quotation: Ibn Hajar's words, say
        near = [q for q in quotes if q != inside and (inside is None or inside[0] <= q[0] and q[1] <= inside[1])]
        before = next((q for q in reversed(near) if q[1] <= s and q[1] >= prev_end - 1), None)
        after = next((q for q in near if q[0] >= e and q[0] <= next_start), None)
        gap = short(before[1], s) if before else ""
        close = before is not None and (len(gap) <= 45 or len(gap) <= 150 and bool(_CITED_BY.search(gap)) and len(re.findall(r"[.!?] ", gap)) <= 2)
        cited_by = bool(_CITED_BY.search(short(max(0, s - 70), s)))
        leads = after is not None and after[0] - e <= 420 and "\n\n" not in f[e : after[0]] and bool(_THEN_QUOTE.match(f[e : after[0]]) or _NARRATES.match(f[e : after[0]]))
        if close and not (leads and not cited_by):
            cite(*before, books, True)
        elif leads:
            cite(*after, books, True)
        elif close:
            cite(*before, books, True)
        else:  # no quotation marks: the sentence itself tells it
            stop = max(prev_end, f.rfind("\n\n", 0, s) + 2 if "\n\n" in f[:s] else 0, inside[0] if inside else 0)
            stop = max(stop, s - 700)
            ends = [m.end() for m in re.finditer(r"[.!?][\"'\u201d)\]]{0,4}\s{1,6}(?=[A-Z\"\u201c'(\[])", answer[stop:s])]
            head = f[stop:s]
            # the words that only lead up to the source are not part of what is told: "... (Narrated by"
            cut = re.search(r"(?:[\s.,;(\[]+|\b)(?:(?:this|it|the (?:hadith|hadeeth|report)|because of the report|as|and|was|is|has been|also)\s+){0,5}(?:narrated|reported|recorded|related|agreed upon|collected|transmitted|classed)\b[^.!?]{0,40}$|[\s.,;(\[]+(?:(?:by|in|from|and|of|both|the|see|imams?)\s+){0,4}$", head[-110:])
            last = stop + (len(head) - len(head[-110:]) + cut.start() if cut and cited_by else len(head))
            ends = [stop + x for x in ends if stop + x < last - 25]
            a = ends[-1] if ends else stop
            if cited_by and last - a >= 30:
                cite(a, last, books, False)
            elif not cited_by:  # "Al-Bukhari narrated that the Prophet used to ..."
                m = re.search(r"[.!?][\"'\u201d)\]]*(?:\s|$)|\n\n", f[e:])
                b = e + (m.start() if m else min(len(f) - e, 300))
                if b - e >= 40 and _NARRATES.match(f[e:b]):
                    cite(e, b, books, False)
    for a, b in quotes:  # quoted as the words of the Prophet, without a source
        if (a, b) in taken or len(answer[a:b].split()) < 5:
            continue
        lead = f[max(0, a - 170) : a]
        lead = re.split(r"[\"\u201c\u201d]", lead)[-1] if not lead.rstrip(" :\"\u201c,").endswith(("said", "says")) else lead
        if _HE_SAID.search(lead) and not _QURAN.match(f[b + 1 : b + 90]) and not _ALLAH_SAYS.search(lead.rstrip("\"\u201c ")):
            cite(a, b, [], True)
    out = [c for c in out if c.books and any(x[0] for x in c.books) or not _QURAN.match(f[c.end + 1 : c.end + 90])]
    return sorted((c for c in out if len(c.text.split()) >= 4), key=lambda c: c.start)
