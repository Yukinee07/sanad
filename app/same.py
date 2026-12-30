"""Is this the same narration, or another one about the same event?

The library groups reports by subject and event, which is wider than what a
reader understands by "the same hadith": everything told about 'A'isha's Hajj is
one group. Here two reports count as the same narration when what is reported,
leaving the chain aside, is largely the same in its telling words.
"""

from __future__ import annotations

import math
import re
from collections.abc import Callable
from functools import lru_cache

from app.text import _AR_STOP, ar_norm, ar_stem

_COMMON = _AR_STOP | frozenset(
    """قال قالت فقال يقول سمعت رسول الله النبي صلي عليه وسلم رضي عنه عنها يا ثم اذا ان انه انها كان كانت لا ما من في علي الي عن مع هذا ذلك الذي التي
    رجل رجلا الناس احد احدكم شيء يوم فلما حين لما قلت فقلت قلنا نحو مثله حديث بمثله نحوه الاسناد لنا لي لك لكم نا انا اني انت هو هي او بن ابن ابي ابو عبد حدثنا اخبرنا""".split()
)
_STEM_COMMON = frozenset(ar_stem(w) for w in _COMMON)


def body(nass: str, mentions: list[tuple[int, int]], matn_start: int | None) -> str:
    """The report without its opening chain."""
    last = 0
    for a, b in sorted(mentions):
        if (matn_start is not None and a >= matn_start) or len(ar_norm(nass[last:a]).split()) > 9:
            break
        last = b
    return nass[last:]


@lru_cache(maxsize=200_000)
def telling(text: str) -> frozenset[str]:
    """The words that carry what is told, reduced to stems."""
    out = set()
    for w in ar_norm(text).split():
        if w in _COMMON or len(w) < 3:
            continue
        s = ar_stem(re.sub(r"^[فوبلك](?=\S{4,})", "", w))
        if s not in _STEM_COMMON and len(s) > 1:
            out.add(s)
    return frozenset(out)


def likeness(a: frozenset[str], b: frozenset[str]) -> float:
    """Shared share of the shorter report, eased towards the longer one."""
    if min(len(a), len(b)) < 2:
        return 0.0
    n = len(a & b)
    return 0.75 * n / min(len(a), len(b)) + 0.25 * n / math.sqrt(len(a) * len(b))


def same(a: frozenset[str], b: frozenset[str], teller: bool = False) -> bool:
    """`teller`: do both go back to the same Companion? Set by reading pairs at every
    level of likeness. From one Companion, reports with even a good part of their
    telling words in common are one narration retold. Two Companions who speak of the
    same thing share some words anyway, so there the wording itself has to be the same."""
    n, short = len(a & b), min(len(a), len(b))
    if n < 2:
        return False
    if teller:
        need = 0.62 if short < 4 else 0.42 if n >= 3 else 0.6
    else:
        need = 0.8 if short < 4 else 0.62 if n < 5 else 0.52
    return likeness(a, b) >= need


def fold(
    ranked: list[tuple[float, int]], group: Callable[[int], int], tell: Callable[[int], frozenset[str]], speaks: Callable[[int], bool], note: Callable[[int], bool] = lambda i: False,
    who: Callable[[int], frozenset[int]] = lambda i: frozenset(),
) -> list[list[tuple[float, int]]]:
    """Bring the copies of one narration together, most relevant first.

    `ranked` is (score, entry id) from best to worst. An entry with almost nothing
    to say joins the best narration of its group. One that only records another
    chain (`note`) stands behind its narration and never alone.
    """
    alike = lambda i, j: same(tell(i), tell(j), bool(who(i) & who(j)))  # noqa: E731
    out: list[list[tuple[float, int]]] = []
    by_group: dict[int, list[list[tuple[float, int]]]] = {}
    late = []
    for score, i in ranked:
        g, mine = group(i), tell(i)
        if note(i) or (g >= 0 and len(mine) < 3):
            late.append((score, i))
        elif g < 0:
            out.append([(score, i)])
        else:
            for m in by_group.setdefault(g, []):
                if any(alike(i, j) for _, j in m[:3]):
                    m.append((score, i))
                    break
            else:
                m = [(score, i)]
                by_group[g].append(m)
                out.append(m)
    for score, i in late:
        g, mine = group(i), tell(i)
        lines = by_group.get(g, []) if g >= 0 else []
        home = next((m for m in lines if any(alike(i, j) for _, j in m[:3])), None)
        if home is None and lines and len(mine) < 3:
            home = lines[0]
        if home is not None:
            home.append((score, i))
        elif speaks(i) and not note(i):
            m = [(score, i)]
            by_group.setdefault(g, []).append(m)
            out.append(m)
    return sorted(out, key=lambda m: -m[0][0])
