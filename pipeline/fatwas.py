"""Read the fatwas of the bodies into one shape.

Not a word of an answer is changed. What is taken out of the running text is what
the web page put around it: the table of contents that Islam Q&A prints above an
answer, and the biography that SeekersGuidance prints below one. Both are kept,
the first as headings and the second as a note about the author.

Banuri Town does not allow its fatwas to be published anywhere else (see ONLY_LINKED in
app/fatwas.py). Its answers are read here to find the hadith they quote, and are then left
out: what is kept is the title, the date, the address and which narrations are cited.
"""

from __future__ import annotations

import json
import re
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path

from app.text import is_arabic

RAW = Path(__file__).resolve().parent.parent / "data" / "raw" / "fatwa"
FILES = {"islamqa": "islamqainfoen_qa", "islamweb": "islamweb_en_qa", "daralifta": "daralifta_qa", "seekers": "seekersguidance_qa", "deoband": "darulifta_deoband_qa", "banuri": "banuri_qa"}
SCHOOLS = {"Hanafi", "Shafi'i", "Maliki"}  # SeekersGuidance files an answer under the school it follows


@dataclass
class Fatwa:
    body: str
    num: str  # the number, or for SeekersGuidance the last part of the address
    url: str
    title: str
    question: str
    answer: str
    mufti: str = ""
    date: str = ""
    topic: str = ""
    school: str = ""
    heads: list[str] = field(default_factory=list)  # the headings inside the answer
    about: str = ""  # who the author is, in the words of the body
    lang: str = "en"
    opens: int | None = None  # where the answer proper begins, where the reader of the source knows it


def rows(name: str):
    with open(RAW / f"{name}.jsonl", encoding="utf-8") as f:
        for line in f:
            yield json.loads(line)


def tidy(s: str) -> str:
    s = (s or "").replace("\r\n", "\n").replace("\u00a0", " ").replace("\u200b", "").replace("\ufeff", "")
    s = re.sub(r"[ \t]+", " ", s)
    return "\n\n".join(p for p in (re.sub(r"\s*\n\s*", " ", x).strip() for x in re.split(r"\n\s*\n", s)) if p)


def contents(answer: str) -> tuple[list[str], str]:
    """Take a table of contents off the top. It lists the headings, and the text
    after it begins with the first of them again, which shows where it ends."""
    m = re.match(r"Table Of Contents\s+", answer)
    if not m:
        return [], answer
    rest = answer[m.end() :]
    words = [w.start() for w in re.finditer(r"\S+", rest[:4000])] + [len(rest)]
    for n in range(min(14, len(words) - 1), 1, -1):
        first = rest[: words[n]].rstrip()
        again = rest.find(first, words[n])
        if again < 0:
            continue
        listed, body = rest[:again].strip(), rest[again:]
        if m := re.search(r"(?:^|\s)((?:First(?:ly)?|I|1|A)\s?[:.)-]\s*)$", listed + " "):  # "Firstly: The ruling on ..."
            listed, body = listed[: m.start()].strip(), rest[again - len(rest[:again]) + rest[:again].rindex(m[1].strip()) :]
        heads, at, left = [], 0, listed
        while left:  # each heading of the list is found again, in order, in the text
            w = [x.end() for x in re.finditer(r"\S+", left[:400])]
            hit = next(((k, p) for k in range(len(w), 0, -1) if (p := _heading(body, left[: w[k - 1]], at)) >= 0), None)
            if hit is None:
                break
            heads.append(left[: w[hit[0] - 1]])
            at = hit[1] + len(heads[-1])
            left = left[w[hit[0] - 1] :].strip()
        if not left:
            return heads, body
        if heads and len(left.split()) >= 5:  # what is left of the list is the opening of the answer
            return heads, f"{left} {body}"
    return [], answer


def _heading(text: str, words: str, at: int) -> int:
    """Where these words stand by themselves, between the end of a sentence and the start of another."""
    if re.fullmatch(r"\w{1,5}", words):  # "The" stands before many a name
        return -1
    while (p := text.find(words, at)) >= 0:
        before, after = text[:p].rstrip()[-1:], text[p + len(words) :].lstrip(" :")[:1]
        if (not before or before in ".!?:;)]}\"'\u201d\u2019\u2026") and (not after or not after.islower() and after not in ",;.)"):
            return p
        at = p + 1
    return -1


_TITLE = r"(?:\[?(?:Shaykha?|Sheikha?|Sh\.|Ustadha?|Ustada|Mawlana|Moulana|Maulana|Mufti|Imam|Sidi|Sister|Sayyid|Habib|Dr\.?|Prof\.?)\]?\.?\s+)"
_DOES = """is was has had began begun teaches taught holds lived lives received completed studied graduated started hails currently grew became joined serves served memorized
    born earned obtained spent works worked founded traveled travelled moved a an the who embarked originally pursued attended converted accepted comes specializes acquired left
    migrated enrolled undertook resides pursues runs leads led commenced returned focused majored""".split()
# The answers are signed "[Shaykh] Farid" or "wassalam, Raidah" as often as with the whole name.
_SHORT = {"abdulrahim": "Abdul-Rahim Reasat", "abdul rahim reasat": "Abdul-Rahim Reasat", "farid": "Farid Dingle", "jamir": "Jamir Meah", "raidah": "Raidah Shah Idil", "faraz khan": "Faraz A. Khan",
          "muhammad ibn adam": "Muhammad ibn Adam al-Kawthari", "zaynab ansari abdulrazacq": "Zaynab Ansari", "sulma": "Sulma Badrudduja", "shazia": "Shazia Ahmad", "abdurragmaan": "Abdurragmaan Khan", "abdul rashim reasat": "Abdul-Rahim Reasat", "gibril f haddad": "Gibril Haddad", "abdurrahman alkharsa": "Abdul Rahman al-Kharsa",
          "abd alrahman alkharsa": "Abdul Rahman al-Kharsa", "abdul rahman alkharsa": "Abdul Rahman al-Kharsa", "mohammad fayez awad": "Muhammad Fayez Awad", "muhammad faiz awad": "Muhammad Fayez Awad"}


def _key(name: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"[^a-z ]", "", name.lower().replace("-", ""))).strip()


def authors(fields: list[str]) -> dict[str, str]:
    """The people who answer for SeekersGuidance, each under the title most often used:
    {"farid dingle": "Shaykh Farid Dingle"}. A name has to stand by itself in the
    author field three times: the field also holds scraps of biographies."""
    count: Counter = Counter()
    for f in fields:
        m = re.fullmatch(rf"({_TITLE}+)([A-Z][\w.'’‘-]*(?: [\w.'’‘-]+){{1,4}})", f.strip() + "")
        if m and not set(m[2].lower().split()) & set(_DOES) and not re.search(_TITLE, m[2] + " "):
            count[re.sub(r"[\[\]]", "", m[1]).strip(), m[2]] += 1
    out: dict[str, str] = {}
    for (title, name), n in count.most_common():
        name = _SHORT.get(_key(name), name)
        if n >= 3:
            out.setdefault(_key(name), f"{title} {name}")
    return out


def written_by(answer: str, given: str, known: dict[str, str]) -> str:
    """Who gave this answer: the person the page names above it, or who signed it.
    The author field comes last, for it often names the scholar who approved it."""

    def person(words: str) -> str:
        w = _key(words).split()
        for n in range(min(6, len(w)), 0, -1):
            k = " ".join(w[:n])
            if hit := known.get(k) or known.get(_key(_SHORT.get(k, ""))):
                return hit
        return ""

    if (m := re.match(rf"Answered by:?\s+{_TITLE}*(.{{4,60}})", answer)) and (p := person(m[1])):
        return p
    for m in reversed(list(re.finditer(rf"\[[^\[\]]{{2,12}}\]\.?\s*(?={_TITLE}*[A-Z])(?:{_TITLE})*(.{{3,50}})", answer))):
        if re.match(_TITLE, m[0] + " ") and (p := person(m[1])):
            return p
    if m := re.search(rf"(?:[Ww]assalam\w*|[.!)\]])[,.\s]+(?:{_TITLE})*([A-Z][\w.'’‘ -]{{3,45}}?)\s*(?:(?:Checked|Reviewed) (?:and|&)|$)", answer[-420:]):
        if p := person(m[1]):
            return p
    names = [p for part in re.split(rf"\s(?={_TITLE})", given) if (p := person(re.sub(rf"^{_TITLE}+", "", part)))]
    return names[-1] if names else ""


def author_note(answer: str, author: str) -> tuple[str, str]:
    """(the answer, the biography under it). It opens with the author's name and what
    he or she does: "Shaykh Yusuf Weltch teaches Arabic, Islamic law and spirituality." """
    starts = [m.start() for m in re.finditer(r"\S+", answer)]
    tail = starts[-520] if len(starts) > 520 else 0
    for who in dict.fromkeys(x for x in (author, "Shaykh Faraz Rabbani") if x):
        first, *rest = re.sub(rf"^{_TITLE}+", "", who).split()
        rx = re.compile(rf"{_TITLE}+{re.escape(first)}(?:\s+{r'\s+'.join(r' ?'.join(map(re.escape, w)) for w in rest)})?(?:\s*\([^)]*\))?\s*,?\s+(?:{'|'.join(_DOES)})\b")
        for m in rx.finditer(answer, tail):
            before = answer[max(0, m.start() - 110) : m.start()]
            if len(answer[: m.start()].split()) >= 12 and re.search(r"Approved|\]|[Ww]assalam|best|success|A+m[ei]+n|guidance|Him|About|Biography|world|[.!?:]\s*$", before):
                return answer[: m.start()].strip(), answer[m.start() :].strip()
    return answer, ""


# --- Deoband: the page prints a heading with the file number, "Fatwa: 1020/1016/L=9/1438"

_COMMENT = re.compile(r"<!--.*?-->", re.S)  # what a word processor left in some pages
_IN_GODS_NAME = re.compile(r"\s*(?:بسم الله الرحمن الرحيم|Bismillah al-Rahman al-Rahim ?!?)\s*")
_DIGIT = "0-9\u0660-\u0669\u06f0-\u06f9"
_CODE = rf"(?:[{_DIGIT}=+/\-–.:\s]|(?:ID|T?S[ND]|[B-HJ-Z][A-Z]?|sd|sn|td|tb|th|h|u)(?![A-Za-z])|[\u0621-\u06d3](?![\u0621-\u06d3]))"
_FILED = re.compile(
    rf"[(\[]?\s*(?:Fatwa\s*(?:ID|No\.?)?|فتو[یىي])\s*(?:\([^)]{{1,6}}\))?\s*[:;]?\s*(?:[^()\[\]\n]{{2,60}}[)\]]|{_CODE}*)"
    rf"|(?P<bare>:?[\s-]*[{_DIGIT}]+\s*[=/\-–]\s*(?:[A-Za-z\u0621-\u06d3]{{1,2}}\s*[=/]\s*)?[{_DIGIT}]{_CODE}*)"
)
_HIJRI = re.compile(r"(?:(?<!\d)(1[0-2]|0?[1-9])\s*/\s*|[=/]\s*)(14(?:2[6-9]|3\d|4[0-6]))(?!\d)")  # the answers online go back to 1426 AH (2005)
_WESTERN = str.maketrans("٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹", "0123456789" * 2)
_MONTHS = {m: k for k, m in enumerate("Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split(), 1)}
_HELLO = re.compile(
    r"(?:(?:as+a?-?l?a+m\w*|wa?|o|u|al?a[iy]\w*k[uo]m\w*|r[ae]h?mat\w*|ull?ah\w*|barak\w*|dear|respected|honou?rable|mufti\w*|sah[ae]b\w*|sahib\w*|sir|brothers?|hazrat|h[ao]zrat|m[ao]u?l[av]na|shaikh|sheikh|hello|salam|janab)\b[\s,.!:'-]*)+"
    r"|(?:(?:السلام|علیکم|عليكم|و?رحمة|و?رحمۃ|الل[هہ]|و?برکات[هہ]|محترم|جناب|مفتی|صاحب|حضرت|بعد|سلام|عرض|ہے|کہ|مفتیان|کرام|قابل|احترام)(?![\u0621-\u06d3])[\s،,.!:۔-]*)+", re.I)


def filed(answer: str) -> tuple[int, str]:
    """(where the answer proper begins, the Hijri date in the file number: "9/1438 AH")"""
    at = m.end() if (m := _IN_GODS_NAME.match(answer)) else 0
    date = ""
    for _ in range(2):  # a few have the number first and the word "Fatwa" after it
        if (m := _FILED.match(answer, at)) is None or m.end() == at or m["bare"] and not ("=" in m[0] or _HIJRI.search(m[0].translate(_WESTERN))):
            break
        at = m.end()
        if found := list(_HIJRI.finditer(m[0].translate(_WESTERN))):
            month, year = found[-1].groups()
            date = f"{int(month)}/{year} AH" if month else f"{year} AH"
    rest = answer[at:]
    return at + len(rest) - len(rest.lstrip(" \n\t:.-)=/")), date


def headline(question: str, most: int = 16) -> str:
    """The first words of a question that has no title of its own, after the greetings."""
    q = re.sub(r"\s+", " ", question).strip().lstrip("?؟ ")
    rest = q[m.end() :] if (m := _HELLO.match(q)) else q
    if len(rest.split()) >= 4:
        q = rest
    words = [m.end() for m in re.finditer(r"\S+", q)]
    for m in re.finditer(r"[?؟]", q[: words[min(len(words), 26) - 1]] if words else ""):
        if len(re.findall(r"\w{2,}", q[: m.start()])) >= 2:
            return q[: m.end()]
    ends = [m.end() for m in re.finditer(r"[.۔!](?=\s|$)", q[: words[min(len(words), 22) - 1]] if words else "") if len(q[: m.end()].split()) >= 5]
    if ends:
        return q[: ends[0]]
    return q if len(words) <= most + 2 else q[: words[most - 1]].rstrip(" ,،:-") + " …"


def deoband(r: dict) -> Fatwa | None:
    if not r.get("url") or r.get("language") == "hi":  # without an address nobody could look it up
        return None
    answer = ""
    for x in _COMMENT.sub(" ", r["answer"]).replace("\u200b", "").replace("\ufeff", "").split("\n"):
        if x := re.sub(r"[ \t\u00a0]+", " ", x).strip():  # lines are also broken in the middle of a sentence
            new = re.search(r"[.۔؟?!:؛;)\]”\"›»،]$|(?:الرحيم|اعلم|best\))$", answer) or re.match(rf"[(\[]?[{_DIGIT}]{{1,2}}\s?[)\].-]|واللہ|Wallahu|دارالا|Darul", x)
            answer += ("\n\n" if new else " ") * bool(answer) + x
    at, date = filed(answer)
    if len(re.findall(r"\w+", re.sub(r"(?:Wallahu Ta|واللہ تعالیٰ اعلم).*$", "", answer[at:], flags=re.S))) < 2:
        return None
    question, title = tidy(r["question"]), re.sub(r"\s+", " ", r["title"]).strip()
    begins = title.removesuffix("...").strip()
    if len(begins) < 3 or re.sub(r"\s+", " ", question).startswith(begins):  # the page had no title: this is the question once more
        title = headline(question) or title
    elif title.endswith("..."):
        title = begins.rstrip(" ,،") + " …"
    if not re.search(r"\w{2}", title):  # nothing but a question mark
        title = headline(answer[at:])
    if not date and (m := re.fullmatch(r"(\w{3}) (\d{1,2}), (\d{4})", r.get("date") or "") or re.fullmatch(r"(?P<d>\d\d)-(?P<m>\w{3})-(?P<y>\d{4})", r.get("date") or "")):
        day, month, year = (int(m["d"]), m["m"], m["y"]) if "d" in m.groupdict() else (int(m[2]), m[1], m[3])
        date = f"{year}-{_MONTHS[month]:02}-{day:02}"
        date = date if date > "2020-10" else ""  # everything older bears the day on which the site moved
    return Fatwa("deoband", r["url"].rstrip("/").split("/")[-1], r["url"], title, question, answer, date=date, lang="ur" if is_arabic(answer[at : at + 900]) else "en", opens=at)


def banuri(r: dict) -> Fatwa | None:
    day, month, year = r["date"].split("-")
    return Fatwa("banuri", str(r["id"]), r["url"], re.sub(r"\s+", " ", r["title"]).strip(), tidy(r["question"]), r["answer"], date=f"{year}-{month}-{day}" if int(year) >= 2009 else "",
                 topic=" / ".join(r["category_path"][:2]), lang="ur", opens=0)


def english(s: str) -> bool:
    s = s[:700]
    return len(re.findall(r"[A-Za-z]", s)) > 0.6 * len(re.sub(r"[\s\d\W]", "", s) or "x")


_CLOSING = re.compile(r"(?:(?:And )?(?:Allaah|Allah|God)(?: Almighty| the Almighty)?,?(?: the Most High,)? (?:alone )?[Kk]nows best|All [Pp]erfect [Pp]raise.*?Messenger)\W*", re.S)


def load() -> list[Fatwa]:
    out: list[Fatwa] = []
    for body, name in FILES.items():
        if read := {"deoband": deoband, "banuri": banuri}.get(body):
            one: dict[tuple[str, str], Fatwa] = {}
            for f in filter(None, map(read, rows(name))):
                one.setdefault((f.num, f.lang), f)
            twice = {n for n, k in Counter(n for n, _ in one).items() if k > 1}
            for f in one.values():  # two of Deoband's numbers were given in both languages
                f.num += f"-{f.lang}" if f.num in twice else ""
            out += one.values()
            continue
        seen: set[str] = set()
        known = authors([r.get("mufti") or "" for r in rows(name)]) if body == "seekers" else {}
        for r in rows(name):
            url, answer = r["url"].rstrip("/"), tidy(r["answer"])
            num = str(r.get("fatwa_id") or r.get("id") or url.split("/")[-1])
            if num in seen or len(_CLOSING.sub("", answer).split()) < 3 or not english(answer):
                continue
            seen.add(num)
            f = Fatwa(body, num, r["url"], re.sub(r"\s+", " ", r["title"]).strip(), tidy(r["question"]), answer, (r.get("mufti") or "").strip(), (r.get("date") or "")[:10])
            if body == "islamweb":
                f.topic, f.mufti = (r.get("category") or "").strip(), ""  # it names itself, not a person
            if body == "daralifta" and f.mufti in ("English Mufti", "Fatwa Council"):
                f.mufti = ""
            if body == "seekers":
                f.school = r["fiqh"] if r.get("fiqh") in SCHOOLS else ""
                f.mufti = written_by(answer, f.mufti, known)
                f.answer, f.about = author_note(answer, f.mufti)
            if body == "islamqa":
                f.heads, f.answer = contents(answer)
            out.append(f)
    return out


if __name__ == "__main__":
    fs = load()
    print(Counter((f.body, f.lang) for f in fs))
    print("with headings", sum(bool(f.heads) for f in fs), "table left in place", sum(f.answer.startswith("Table Of") for f in fs))
    print("with a note about the author", sum(bool(f.about) for f in fs))
