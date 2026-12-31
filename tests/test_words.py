"""Every text of the interface stands in Arabic, Urdu and Malay as well (web/src/words.ts)."""

import json
import re
from pathlib import Path

import pytest

from app import detail, fatwas, store

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "web" / "src"
STRING = r'"((?:[^"\\]|\\.)*)"'
ENTRY = re.compile(rf'^  (?:{STRING}|(\w+)): \[{STRING}, {STRING}, {STRING}\],$', re.M)


def words() -> dict[str, tuple[str, str, str]]:
    plain = lambda s: json.loads(f'"{s}"')  # noqa: E731
    return {plain(m[1]) if m[1] is not None else m[2]: (plain(m[3]), plain(m[4]), plain(m[5])) for m in ENTRY.finditer((SRC / "words.ts").read_text(encoding="utf-8"))}


WORDS = words()


def used() -> set[str]:
    """What stands in t("...") and tx("..."), also behind a condition, and what is counted."""
    out = set()
    for f in SRC.rglob("*.tsx"):
        s = f.read_text(encoding="utf-8")
        out |= {json.loads(f'"{m}"') for m in re.findall(rf"\b(?:t|tx)\(\s*{STRING}", s)}
        for call in re.findall(r"\b(?:t|tx)\(\s*(?!\")[^;{}]*?\?[^;{}]*", s):
            out |= {json.loads(f'"{m}"') for m in re.findall(rf"[?:]\s*{STRING}", call)}
        out |= {f"{{n}} {many or one + 's'}" for one, many in re.findall(r'plural\([^,()]+(?:\([^)]*\))?[^,()]*, "([^"]+)"(?:, "([^"]+)")?\)', s)}
    return out


def server() -> set[str]:
    """The sentences that come from the server. A gap for the name of a book is written {coll}."""
    out = {x for t in store.TIERS.values() for x in t[1:]} | {x for t in store.TYPES.values() for x in t[1:]}
    long = [*detail.BASIS.values(), detail.NOTE_ONLY, *detail.NOTES.values()]
    long += re.findall(r'" ([A-Z][^"]+\.)"', (ROOT / "app" / "detail.py").read_text(encoding="utf-8").split("def grade_block")[1].split("def said_by")[0])
    for s in long:
        out |= set(re.split(r"(?<=\.) (?=[A-Z])", s.replace("{source}", "{coll}")))
    out |= {x for name, says, _ in fatwas.BODIES.values() for x in (name, says)}
    out |= {m for m in re.findall(r'HTTPException\(4\d\d, "([^"]+)"\)', (ROOT / "app" / "main.py").read_text(encoding="utf-8"))}
    out |= {r[0] for q in ("SELECT DISTINCT grader FROM grades", "SELECT DISTINCT name_en FROM collections", "SELECT DISTINCT author_en FROM collections", "SELECT DISTINCT rank_en FROM lib.rawi WHERE rank_en <> ''") for r in store.db().execute(q)}
    return out


def test_the_list_is_read_whole():
    assert len(WORDS) == len(re.findall(r'^  (?:"|\w)[^\n]*\],$', (SRC / "words.ts").read_text(encoding="utf-8"), re.M)) > 350


def test_no_text_of_the_pages_is_missing():
    assert len(used()) > 230
    assert sorted(used() - {""} - set(WORDS)) == []


def test_no_sentence_of_the_server_is_missing():
    assert sorted(server() - set(WORDS)) == []


@pytest.mark.parametrize("key", WORDS)
def test_each_is_complete(key):
    gaps = sorted(re.findall(r"\{\w+\}", key))
    for lang, s in zip(("ar", "ur", "ms"), WORDS[key]):
        assert s and "\u2014" not in s, lang
        assert sorted(re.findall(r"\{\w+\}", s)) == gaps, lang
