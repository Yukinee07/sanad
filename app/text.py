"""Text normalisation shared by the build pipeline and the server.

Queries and documents must pass through exactly the same functions, so nothing
else in the project is allowed to normalise text on its own.
"""

from __future__ import annotations

import re
import unicodedata

# --- Arabic ---------------------------------------------------------------

_AR_MARKS = re.compile(
    "[\u0610-\u061a\u064b-\u065f\u0670\u06d6-\u06ed\u0640"
    "\u200b-\u200f\u202a-\u202e\u2066-\u2069\ufeff]"
)
_AR_MAP = str.maketrans(
    {
        "\u0623": "\u0627",  # alef with hamza above
        "\u0625": "\u0627",  # alef with hamza below
        "\u0622": "\u0627",  # alef madda
        "\u0671": "\u0627",  # alef wasla
        "\u0649": "\u064a",  # alef maqsura
        "\u06cc": "\u064a",  # farsi yeh
        "\u0624": "\u0648",  # waw with hamza
        "\u0626": "\u064a",  # yeh with hamza
        "\u0629": "\u0647",  # teh marbuta
        "\u06a9": "\u0643",  # farsi keheh
        "\u06af": "\u0643",  # gaf
        "\u06c1": "\u0647",  # heh goal
        "\u06be": "\u0647",  # heh doachashmee
    }
)
_NON_AR = re.compile("[^\u0621-\u064a]+")
AR_LETTER = re.compile("[\u0621-\u064a\u066e-\u06d3]")

# Honorifics vary freely between editions (spelled out, abbreviated, omitted),
# so they are removed before two texts are compared. Written in normalised form.
_HONORIFICS = [
    "صلي الله عليه وعلي اله وصحبه وسلم",
    "صلي الله عليه وعلي اله وسلم",
    "صلي الله عليه واله وسلم",
    "صلي الله عليه و سلم",
    "صلي الله عليه وسلم",
    "صلي الله تعالي عليه وسلم",
    "صلوات الله عليه وسلامه",
    "صلوات الله عليه",
    "صلي الله عليه",
    "عليه الصلاه والسلام",
    "عليهما السلام",
    "عليهم السلام",
    "عليها السلام",
    "عليه السلام",
    "رضوان الله عليهم",
    "رضوان الله عليه",
    "رضي الله تعالي عنهما",
    "رضي الله تعالي عنهم",
    "رضي الله تعالي عنها",
    "رضي الله تعالي عنه",
    "رضي الله عنهما",
    "رضي الله عنهم",
    "رضي الله عنهن",
    "رضي الله عنها",
    "رضي الله عنه",
    "رحمه الله تعالي",
    "رحمه الله",
    "تبارك وتعالي",
    "سبحانه وتعالي",
    "عز وجل",
    "جل وعز",
    "تعالي",
]
_HONORIFIC_RE = re.compile(
    r"(?<![\u0621-\u064a])(?:" + "|".join(_HONORIFICS) + r")(?![\u0621-\u064a])"
)


def ar_norm(s: str) -> str:
    """Bare consonantal Arabic: no marks, unified letters, single spaces."""
    s = unicodedata.normalize("NFC", s or "")
    s = s.replace("\ufdfa", " صلى الله عليه وسلم ").replace("\ufdfb", " جل جلاله ")
    s = _AR_MARKS.sub("", s).translate(_AR_MAP)
    return _NON_AR.sub(" ", s).strip()


def ar_bare(s: str) -> str:
    """Ordinary modern spelling: vowel marks removed, letters untouched. Embedding
    models were trained on text like this; vowelled text falls apart into noise."""
    s = unicodedata.normalize("NFC", s or "").replace("\ufdfa", "صلى الله عليه وسلم")
    return re.sub(r"\s+", " ", _AR_MARKS.sub("", s)).strip()


def ar_compare_tokens(s: str) -> list[str]:
    """Tokens for deciding whether two Arabic texts are the same narration."""
    t = _HONORIFIC_RE.sub(" ", " " + ar_norm(s) + " ")
    return [w for w in t.split() if w not in ("و", "ح")]


# Letters that Urdu writes in shapes of its own, on top of those above
_UR_MAP = {**_AR_MAP, 0x06C3: "\u0647", 0x06C2: "\u0647", 0x06C0: "\u0647", 0x06D5: "\u0647", 0x06D2: "\u064a", 0x06D3: "\u064a", 0x06BA: "\u0646", 0x0674: None}
_DIGITS = {ord(a): b for a, b in zip("\u0660\u0661\u0662\u0663\u0664\u0665\u0666\u0667\u0668\u0669\u06f0\u06f1\u06f2\u06f3\u06f4\u06f5\u06f6\u06f7\u06f8\u06f9", "0123456789" * 2)}
_AR_WORD = re.compile("[\u0610-\u061a\u0621-\u065f\u066e-\u06d3\u06d5-\u06ed]+")


def ar_plain(s: str) -> str:
    """One shape for every letter and digit, in Arabic and in Urdu. All other signs stay."""
    return _AR_MARKS.sub("", unicodedata.normalize("NFC", s or "")).translate(_UR_MAP).translate(_DIGITS)


_UR_INDEX = {k: v for k, v in _UR_MAP.items() if k != 0x06AF}
_NOT_UR = re.compile("[^\u0621-\u064a\u0679\u067e\u0686\u0688\u0691\u0698\u06af]+")


def ur_index_text(s: str) -> str:
    """Urdu for the full-text index, and what a question in Urdu is turned into. The letters
    that Arabic does not have stay, or "to cook" would be the same word as "a song"."""
    return _NOT_UR.sub(" ", _AR_MARKS.sub("", unicodedata.normalize("NFC", s or "")).translate(_UR_INDEX)).strip()


_UR_STOP: frozenset[str] = frozenset(ur_index_text(
    "کا کی کے کو سے میں پر نے ہے ہیں تھا تھی تھے ہو ہوں ہوا ہوئی گیا گئی گئے کر کرے کریں کرنا کرنے کرتا کرتی کرتے کیا کیسے کیسا کیسی کون کس کسی کوئی کب کہاں کیوں کتنا کتنے یہ وہ اس ان جو جس جن تو بھی ہی اور یا کہ "
    "اگر مگر لیکن تک ساتھ لیے لئے والا والے والی میرا میری میرے مجھے مجھ ہم ہمیں آپ اپنا اپنی اپنے ایک نہیں نہ مت رہا رہی رہے دیا دی دے دیں سکتا سکتی سکتے جائے جاتا جاتی جاتے ہوتا ہوتی ہوتے جائز اسلام حکم نبی رسول "
    "پتہ معلوم بہت کچھ اب پہلے بعد وقت").split())


def ur_query_terms(q: str) -> list[str]:
    """The words of a question in Urdu that say what it is about."""
    return [w for w in dict.fromkeys(ur_index_text(q).split()) if w not in _UR_STOP and len(w) > 1]


def ar_places(s: str) -> list[tuple[int, int, str]]:
    """(start, end, word) for the words that ar_compare_tokens gives, so that what is
    found in them can be shown in the text. Urdu's letters are read as well."""
    out = [(m.start(), m.end(), w) for m in _AR_WORD.finditer(s) if (w := ar_norm(m[0].translate(_UR_MAP))) and " " not in w]
    line, whose = "", []
    for k, (_, _, w) in enumerate(out):
        line += w + " "
        whose += [k] * (len(w) + 1)
    honour = {k for m in _HONORIFIC_RE.finditer(line) for k in whose[m.start() : m.end()]}
    return [x for k, x in enumerate(out) if k not in honour and x[2] not in ("\u0648", "\u062d")]


_HIM = re.compile(
    r"رسول الله|النبي |نبي الله|صلي الله عليه|ا?ب[اوي]? القاسم|رسوله |نبيكم|نبينا|مرفوعا |يرفعه |رفعه |يبلغ به|روايه |ينميه "
)
_LIKEWISE = re.compile(r"(?:هذا|بهذا) (?:الاسناد|الحديث|الخبر)|باسناد|مثله|نحوه|بمثل|بنحو|بمعن|معني حديث")


_ALLAH_SAYS = re.compile(
    r" (?:و|ف|ثم )?(?:قال|يقول|فيقول|اوحي) (?:الله|ربكم|ربك|ربنا|ربي|الرب|رب العزه|الجبار) | (?:عن|من) ربه | عن الله | (?:و|ف)?ان الله (?:عز وجل |تعالي |تبارك وتعالي |جل وعلا )?(?:قال|يقول|اوحي)"
    r"| فيما (?:روي|يروي|يرويه) | من يدعوني | انا عند ظن عبدي "
)


def attribution(type_no: int | None, ar: str) -> int | None:
    """The library's label for whose words these are, kept only when the text bears
    it out. The labels are wrong often enough that an unsupported one is dropped."""
    if type_no is None:
        return None
    t = ar_norm(ar) + " "
    him = bool(_HIM.search(t))
    if type_no == 0 and not _ALLAH_SAYS.search(" " + t):
        type_no = 1  # Allah speaks inside a story the Prophet tells: a Prophetic hadith all the same
    if type_no in (0, 1):
        return type_no if him or _LIKEWISE.search(t) else None
    return None if him else type_no


_AR_PREFIXES = ("وال", "بال", "كال", "فال", "لل", "ال")
_AR_SUFFIXES = ("هما", "كما", "هم", "هن", "كم", "نا", "ها", "ات", "ان", "ون", "ين", "يه", "ه", "ي")


def ar_stem(w: str) -> str:
    """Light stemming (after Larkey's light10): conservative and predictable."""
    if len(w) > 3 and w[0] == "و":
        w = w[1:]
    for p in _AR_PREFIXES:
        if w.startswith(p) and len(w) - len(p) >= 3:
            w = w[len(p) :]
            break
    for x in _AR_SUFFIXES:
        if w.endswith(x) and len(w) - len(x) >= 3:
            w = w[: -len(x)]
            break
    return w


_AR_STOP = frozenset(
    """من في علي الي عن ان انه انها قال قالت قالوا فقال فقالت ثم او ما لا لم لن هو هي هذا هذه ذلك تلك
    الذي التي الذين كان كانت يكون به له لها لهم بها فيه فيها منه منها عليه عليها اليه اليها قد كل بن ابن ابي ابو
    ام بنت حدثنا حدثني اخبرنا اخبرني انبانا سمعت سمع يقول تقول رسول الله النبي صلي وسلم رضي عنه عنها عنهما
    يا اذا حتي بعد قبل مع بين هل ايها اي انا انت نحن هم كما فلا ولا فان وان فاذا واذا الا اما وهو وهي
    حديث احاديث الحديث الاحاديث ماهو ماهي ماذا كيف متي اين لماذا كم حكم فضل""".split()
)


def ar_index_text(s: str) -> str:
    """What goes in the Arabic full-text index (and what queries are turned into)."""
    return " ".join(ar_stem(w) for w in ar_norm(s).split())


def ar_query_terms(s: str) -> list[str]:
    out: list[str] = []
    for w in ar_norm(s).split():
        if w in _AR_STOP or len(w) < 2:
            continue
        t = ar_stem(w)
        if t not in out:
            out.append(t)
    return out


def is_arabic(s: str) -> bool:
    letters = [c for c in s if c.isalpha()]
    if not letters:
        return False
    return sum(1 for c in letters if AR_LETTER.match(c)) / len(letters) > 0.5


_UR_ONLY = re.compile("[\u0679\u0688\u0691\u06ba\u06c1\u06be\u06d2]")


_UR_AND_FA = re.compile("[\u067e\u0686\u0698\u06a9\u06af\u06cc]")
_FARSI = re.compile(r"(?<!\w)(?:است|را|می|این|آیا|چیست|چه|برای|هست|باید|کند|شود|کردن|بودن)(?!\w)")


def is_urdu(s: str) -> bool:
    """Written in Urdu: by the letters that neither Arabic nor Persian has, or by those it
    shares with Persian where no Persian word stands among them."""
    return is_arabic(s) and bool(_UR_ONLY.search(s) or _UR_AND_FA.search(s) and not _FARSI.search(s))


# --- English --------------------------------------------------------------

_QUOTES = str.maketrans(
    {
        "\u2018": "'", "\u2019": "'", "\u02bb": "'", "\u02bc": "'", "\u02be": "'", "\u02bf": "'",
        "`": "'", "\u00b4": "'", "\u201c": '"', "\u201d": '"', "\u2013": "-", "\u2014": "-",
    }
)


def en_fold(s: str) -> str:
    """Lowercase ASCII-ish English with curly quotes and macrons folded away."""
    s = unicodedata.normalize("NFKD", (s or "").translate(_QUOTES))
    s = "".join(c for c in s if not unicodedata.combining(c))
    return s.lower()


def en_index_text(s: str) -> str:
    """Apostrophes inside transliterations are noise: Jumu'ah -> jumuah."""
    s = en_fold(s)
    s = re.sub(r"(?<=[a-z])'(?=s\b)", " ", s)  # possessive
    return re.sub(r"\s+", " ", re.sub(r"[^a-z0-9 ]+", " ", s.replace("'", ""))).strip()


def tidy(s: str) -> str:
    """Collapse the hard line wraps left over from the source pages.

    Wording is never altered: only whitespace changes.
    """
    s = (s or "").replace("\r\n", "\n").replace("\u00a0", " ")
    paras = re.split(r"\n\s*\n", s)
    paras = [re.sub(r"\s+", " ", p).strip() for p in paras]
    return "\n\n".join(p for p in paras if p)


def passages(text: str, size: int = 190, limit: int = 240) -> list[str]:
    """Long narrations are searched in overlapping pieces. The vectors on disk were
    made from these exact pieces, so changing this means embedding again."""
    words = text.split()
    if len(words) <= limit:
        return [text]
    out, cur = [], []
    for sent in re.split(r"(?<=[.!?\"'])\s+", text):
        w = sent.split()
        while len(w) > size:
            cur += w[:size]
            w = w[size:]
            out.append(" ".join(cur))
            cur = []
        if len(cur) + len(w) > size and cur:
            out.append(" ".join(cur))
            cur = cur[-25:]  # a little overlap keeps a thought from being cut in two
        cur += w
    if cur:
        out.append(" ".join(cur))
    return out


def clean_question(q: str, most: int = 400) -> str:
    """What was typed or pasted, as one line of ordinary characters. Arabic vowel
    signs are dropped: a pasted narration has as many of them as letters."""
    q = "".join(" " if unicodedata.category(c)[0] in "CZ" and c not in "\u200c\u200d" else c for c in unicodedata.normalize("NFC", q or "") if c != "\ufffd")
    q = re.sub(r"\s+", " ", ar_bare(q) if is_arabic(q) else q).strip()
    return q if len(q) <= most else q[:most].rsplit(" ", 1)[0]


def locate(text: str, piece: str) -> int:
    """Where a piece made by `passages` begins in the original text."""
    words = piece.split()[:8]
    m = re.search(r"\s+".join(re.escape(w) for w in words), text) if words else None
    return m.start() if m else 0


_KIND = r"(?:hadith|hadeeth|ahadith|traditions?|narrations?|versions?|reports?)"
_SAME = r"(?:same|similar|above|aforesaid|abovementioned|above-mentioned|mentioned|identical|foregoing|preceding|like)"
_ONLY_A_CHAIN = re.compile(
    rf"^\W*(?:\([^)]*\)\s*)?(?:(?:and|the|this|a|an|another|that)\s+)*(?:{_SAME}\s+)*{_KIND}\b[^\"“‘:]{{0,200}}?\b(?:narrated|reported|transmitted|related|handed down|chains?|isnad|authority)\b"
    rf"|^\W*(?:another|other|a different) chains?\b",
    re.I,
)
_SAME_AGAIN = re.compile(
    rf"^[^\"“‘:.]{{0,120}}?\b(?:narrate[sd]?|report(?:s|ed)?|relate[sd]?|transmit(?:s|ted)?)\b[^\"“‘:.]{{0,40}}?\b(?:the same|a similar|this|the aforesaid) {_KIND}\b|\bchains? of (?:transmitters|narrators|authorities)\b", re.I
)


_POINTER = re.compile(
    r"""[(\[][^)\]]{0,60}?\b(?:above|previous|preceding|following|no\.?\ ?\d+|hadith\ (?:no\.?\ ?)?\d+)\b[^)\]]*[)\]]
      | \b(?:the\ )?(?:same|similar(?:ly)?|like|as|see)\b[^."]{0,40}?\b(?:above|previous|preceding|no\.?\ ?\d+|hadith)\b
      | \(?above[-\ ]mentioned\)? | like\ this\W*$ | (?:and\ )?(?:he\ )?(?:the\ |narrated\ the\ )?rest\ of\ the\ (?:hadith|tradition).*$""",
    re.I | re.X | re.S,
)
_FILLER = frozenset(
    """i we he she they the a an of to in on with and or that this it from was were is so then said say saying says heard hear reported narrated narrates related transmitted mentioned stated
    allah allahs messenger apostle prophet may peace be upon him pleased ibn bin b abu umm narration narrations hadith hadlth tradition traditions statement also different chain words""".split()
)


def _content(s: str) -> int:
    return sum(w not in _FILLER and not w.isdigit() for w in en_index_text(s).split())


def chain_note(en: str, narrator: str | None = "") -> bool:
    """Does the entry only say that the narration before it has another chain?
    "This hadith has been narrated by Zuhri with the same chain of transmitters."
    One that goes on to tell something of its own is a narration."""
    s = re.sub(r"\s+", " ", en or "").strip()
    n = len(s.split())
    if not s or n > 60:
        return False
    said = re.split(r"[:\"“‘]", s, maxsplit=1)
    rest = len(said[1].split()) if len(said) > 1 else 0
    if len(said) > 1 and _content(_POINTER.sub(" ", said[1])) >= 8:
        return False
    if rest <= 25 and _ONLY_A_CHAIN.search(s) or (n <= 30 and rest <= 6 and _SAME_AGAIN.search(s)):
        return True
    # "As above.", "I said to Anas like (that mentioned above)": a pointer and little else
    if n > 28:
        return False
    if _POINTER.search(s):
        return _content(_POINTER.sub(" ", s)) <= 3
    return bool(narrator and _POINTER.search(narrator)) and _content(s) <= 2


_NOTE_HERE = re.compile(r"(?:^|\s)\(?(?:Translator's )?N(?:ote|OTE)\s?:")
_STAR_NOTE = re.compile(r"\n\s*\*{1,2}\s*:?\s*(?=[A-Z\"“‘'(])|(?<=[.’”\"\]])\s+\*\s(?=[A-Z])")


def split_note(en: str) -> tuple[str, str | None]:
    """The narration, and the translator's footnotes printed after it."""
    cut = len(en)
    if m := _NOTE_HERE.search(en):
        cut = m.start()
    for n in ("1", "2"):  # "... with a stick.[1] [1] The corner of the Ka'bah in which ..."
        marks = [m for m in re.finditer(rf"\[{n}\]", en[:cut])]
        if len(marks) > 1 and re.search(r"\w{3}", en[marks[-1].end() : cut]) and len(en[: marks[-1].start()].split()) >= 3:
            cut = marks[-1].start()
            if n == "2" and (one := re.search(r"\[1\][^\[\]]{4,160}$", en[:cut])) and len(re.findall(r"\[1\]", en[:cut])) != 1:
                cut = one.start()
            break
        if len(marks) == 1 and re.match(r"\s*(?:Meaning|I\.e\.|That is|See )", en[marks[0].end() : cut]) and len(en[: marks[0].start()].split()) >= 6:
            cut = marks[0].start()
            break
    if (m := _STAR_NOTE.search(en[:cut])) and "*" in en[: m.start()] and len(en[: m.start()].split()) >= 3:
        cut = m.start()
    text, note = en[:cut].rstrip(), en[cut:].strip()
    if not note:
        return re.sub(r"\s?\[\d{1,2}\]$", "", text), None
    if note.startswith("(") and note.endswith(")"):
        note = note[1:-1]
    return text, note


_REMARK = re.compile(
    r"""(?:^|(?<=[.!?"”’'\])*])\s+|\n\s*)[\[("“']*(?:
      (?:Yahya\ said,?\ (?:that\ )?(?:he\ heard\ )?["“']*)?Malik,?\ (?:said(?!\ that\ he\ (?:had\ )?heard)|spoke|speaking|was\ asked|stated|added|explained|disapproved|summed)
      | Abu\ Daw(?:u|oo)d\ said | Ab[uū]\ [`‘'’]?(?:E|I|Ei)[iī]?s[aā]\b[^.:]{0,20}?\ said | At-Tirmidhi\ said
      | Abu\ [`‘'’]?Abdur?-Rahm[aā]n\ (?:\(?An-Nasa'?i\)?\ )?said | Abu\ [`‘'’]?Abdullah\ (?:\(?(?:bin\ Majah|Ibn\ Majah|al-Bukhari)\)?\ )?said | (?:Imam|Al-)\ ?(?:Muslim|Bukhari)\ said
      | (?:He\ said:?\ ?["'\])]*\ ?)?There\ (?:is|are|was)\ (?:also\ |other\ )*(?:narrations?|something|more\ dialogue)\ (?:on\ this|in\ the\ Hadith) | Commentary\b
      | (?:(?:He|Ab[uüū]\ [`‘'’]?(?:E|I|Ei)[iī]?s[aā])\ said:?\ ?["'\])]*\ ?)?(?:And\ )?(?:This|The|That)\ [Hh]ad[iī]th\b(?=[^.]{0,70}\b(?:Hasan|Hassan|Sahih|Gharib|Da'if|Munkar|Mursal|more\ statements)\b)
      | And\ this\ is\ a\ (?:Hasan|Sahih|Gharib)\b | (?:Imam\ )?Malik\ (?:commented|said) | Abu\ Daw(?:u|oo)d\ says | Abu\ (?:`|‘|'|’)?Abdur-Rahman\ \(An-Nasi\)\ said
      | Abu\ Ishaq\ \(a\ student\ of | (?:Translator's\ )?Notes?:
    )""",
    re.X | re.M,
)


def narration_end(en: str) -> int:
    """Where the narration stops and a remark by the compiler or translator begins:
    "Malik said, ...", "Abu Dawud said: ...", "Commentary". An entry that opens
    with such words is itself the report, so the first ones do not count."""
    for m in _REMARK.finditer(en):
        before = en[: m.start()].rstrip()
        if len(before.split()) >= 6 and not re.search(r"\b(?:b|bin|ibn|bint)\.?$", before, re.I):  # "Ka'b b. Malik said"
            return m.start()
    return len(en)


_NAME_EN = r"(?:(?:the |a )?(?:freed slave|mother|wife|daughter|son|father) of )?[`'‘’ʼ\"]?(?:a[dlnrstz]h?-[`'‘’ʼ]?)?[A-Z][^:,;(\n]{1,60}?"
_TELLERS = [
    re.compile(rf"^\W*Narrated?\W* (?:by |from |that )?({_NAME_EN})\s*(?:, [^:]{{1,45}})?(?:\([^)]*\)\s*)?(?::|$|\(| that\b| who\b| from (?:his|her)\b| said\b| in another\b)"),
    re.compile(rf"^\W*(?:It (?:was|is|has been) |This (?:hadith|tradition) (?:was|has been) )?(?:also )?(?:narrated|reported|related|transmitted)(?: \w+ly)? (?:from|by|on the authority of|that) ({_NAME_EN})(?: \([^)]*\))?(?:,|:| that\b| who\b| said\b| from\b| as\b|\.)"),
    re.compile(rf"^\W*(?:On|Upon) the authority of ({_NAME_EN})(?: \([^)]*\))?(?:,|:| that\b| who\b| said\b)"),
    re.compile(rf"^\W*({_NAME_EN}),?(?: \([^)]*\))? (?:reported|narrated|related|said|told|asked|heard|saw)\b"),
]
_NOT_A_TELLER = re.compile(r"Messenger|Prophet|Apostle|(?<!d )\bAllah(?:'s)?$|^(?:He|She|They|We|I|It|The|A|An|My|His|Her|When|If|One|Some|This|That|There|People|Whoever|In|On|Once|Narrat\w*|Another)\b(?![-'`‘’ʼ]\w{2})|^Yahya$", re.I)


def teller(narrator: str, en: str) -> str | None:
    """Who the English says a report comes from: "Narrated Abu Huraira:" """
    for s in (narrator or "", (en or "")[:220]):
        s = re.sub(r"\s+", " ", s).strip()
        for rx in _TELLERS:
            m = rx.match(s)
            if m and not _NOT_A_TELLER.search(m.group(1)) and len(m.group(1).split()) <= 9:
                return m.group(1).strip(" `'‘’ʼ\"")
        if s == (narrator or "").strip() and re.fullmatch(r"\W*(?:Abu|Ibn|Umm|[A-Z][\w'-]+)(?: [\w'`-]+){0,5}:", s):  # "Abu Huraira:" and no more
            name = s.strip(" :`'‘’")
            if not _NOT_A_TELLER.search(name) and not re.match(r"(?:Narrat|Report|Relat|Transmit)\w*\b", name):
                return name
    return None
