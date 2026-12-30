"""Turning a scholar's printed verdict into a class that can be sorted.

The printed words are always kept and shown. The class only decides which
group a narration is listed under, and nothing here ever invents a verdict:
wording that does not state one (for example "its narrators are reliable")
returns None.

Classes, strongest first: sahih, hasan_sahih, hasan, daif, daif_jiddan, mawdu.
A scholar who accepts a narration except for part of it is "partial": neither side.
"""

from __future__ import annotations

import re

from app.text import ar_bare, ar_norm, en_fold

ACCEPTED = {"sahih", "hasan_sahih", "hasan"}
WEAK = {"daif", "daif_jiddan", "mawdu"}
ORDER = ["sahih", "hasan_sahih", "hasan", "daif", "daif_jiddan", "mawdu"]
LABEL = {
    "sahih": "Sahih",
    "hasan_sahih": "Hasan Sahih",
    "hasan": "Hasan",
    "daif": "Da'if",
    "daif_jiddan": "Very weak",
    "mawdu": "Fabricated",
    "partial": "Accepted in part",
}

# --- English labels -------------------------------------------------------


_EN_FIRST = [
    ("mawdu", r"mawdu|maudu|fabricat|batil"),
    ("daif_jiddan", r"(?:very|extremely) (?:da'?if|da'?eef|weak)|da'?[ie]+f jidd|matruk"),
    ("daif", r"\bda[ ,']?if\b|da'?eef|\bweak\b|munkar|sha+dh|mursal|malool|ma'lul"),
    ("hasan_sahih", r"hasan sah[ie]+h|sah[ie]+h hasan"),
    ("sahih", r"sah[ie]+h|agreed upon|muttafaq|mutawatir"),
    ("hasan", r"\bhasan|\bqawi\b|\bgood\b|\bjayy?id\b"),
]
_EN_FIRST = [(c, re.compile(p)) for c, p in _EN_FIRST]


def classify_en(g: str) -> str | None:
    """The opening words carry the ruling; remarks about one chain come after."""
    s = re.sub(r"\s+", " ", re.sub(r"[\[\]()]", " ", en_fold(g))).strip(" .,-")
    if not s or re.search(r"\b1\s*:.*\b2\s*:", s):  # several texts under one number
        return None
    m = re.search(r"wal-?\s*hadith (sahih|hasan|da'?if)", s)
    if m:
        s = m.group(1)
    found = None
    for cls, rx in _EN_FIRST:
        m = rx.search(s)
        if m and (found is None or m.start() < found[0]):
            found = (m.start(), cls)
    return found[1] if found else None


# --- Arabic wording -------------------------------------------------------
#
# A printed verdict opens with the ruling and then goes on to discuss narrators
# and cite other books ("hasan - <Sahih Abi Dawud> (1940)"). Only the opening is
# read for the ruling; the rest is searched for one thing, an explicit clause
# that the narration itself is sound even though this chain is not.

_CUT = re.compile(r"\s-\s|[\u00ab\u201c\"(\[]|(?<=[\u0621-\u064a])\s*:\s")
# The scholar turns from this chain to the narration itself: "a weak chain, but the
# hadith is sound". The turning word and "the" matter, because without them these may
# be words he quotes ("and he said: this is a sahih hadith") or another man's hadith
# that he cites beside it ("Hudhayfa's hadith takes its place, and it is a hasan hadith").
_TURN = r"(?:و|ف|(?:لكن|ولكن|غير ان|الا ان|بيد ان|وان|فان|اما|واما|و?يتحصل ان|و?يبدو ان|و?يظهر ان|و?تبين ان) )"
_ITSELF = r"(?:الحديث|المتن|الاثر|الخبر|متنه|متن الحديث|متن هذا الحديث)(?: نفسه| هذا| في نفسه)? (?:فهو )?"
_NOT_AS_IT_IS = r"(?!(?:بمعناه|معناه|المعني|عند المصنف|عند المؤلف|عنده|بلفظ) )"
_SOUND, _FAIR = r"(?:صحيح|متفق عليه|ثابت)", r"(?:حسن|جيد|قوي)"
_SOUND_ITSELF = re.compile(rf" {_TURN}{_ITSELF}{_SOUND} {_NOT_AS_IT_IS}| والحديث في الصحيحين | (?:والحديث|ولكن الحديث|لكن الحديث) (?:عند|رواه|اخرجه) (?:البخاري|مسلم) ")
_FAIR_ITSELF = re.compile(rf" {_TURN}{_ITSELF}{_FAIR} {_NOT_AS_IT_IS}")
# These count only before he starts citing books and people.
_SOUND_HERE = re.compile(rf" (?:وهو|وهذا|فهو) (?:ال)?حديث {_SOUND} {_NOT_AS_IT_IS}| (?:ولكنه|لكنه) (?:حديث )?{_SOUND} {_NOT_AS_IT_IS}| (?:ولكن |لكن |ولكنه |وهو |والحديث )متفق عليه ")
_FAIR_HERE = re.compile(rf" (?:وهو|وهذا|فهو) (?:ال)?حديث {_FAIR} {_NOT_AS_IT_IS}| (?:ولكنه|لكنه) (?:حديث )?{_FAIR} {_NOT_AS_IT_IS}")

_FIRST = [
    ("mawdu", r"موضوعا?|باطل|كذب|مكذوب|مختلق|لا اصل له"),
    ("daif_jiddan", r"ضعيفه? جدا|شديد الضعف|واه|واهي|واهيه|تالف|متروك|هالك|ساقط|تركوه|كذاب|كذبه|كذبوه"),
    ("daif", r"(?:لم|لا|ليس|ما) (?:يصح|بصحيح|صحيح|يثبت|بثابت|بذاك|بالقوي|بثقه)|غير صحيح"),
    ("hasan_sahih", r"حسن صحيح"),
    ("sahih", r"صحيح|صحيحان|صحيحه"),
    ("hasan", r"حسن|حسنه|حسنان|قوي|جيد|محتمل للتحسين|قابل للتحسين"),
    (
        "daif",
        r"ضعيف|ضعيفه|ضعيفان|ضعفاء|بالضعفاء|بالمجاهيل|ضعف|لضعفه|ضعفوه|ضعفه|لين|منكر|شاذ|منقطع|منقطعه|مرسل|معضل|معلق|مظلم|انقطاع|ارسال|جهاله|مجهول|مجهولان|مجاهيل|اضطراب|مضطرب|علتان|مدلس وقد عنعن",
    ),
    ("sahih", r"علي شرط\S*|متفق عليه|(?:اخرجه|رواه) (?:البخاري|مسلم|الشيخان)"),
]
_FIRST = [(c, re.compile(r" (?:ب|بل |و|ف|انه |هو )?(?:" + p + r") ")) for c, p in _FIRST]


def _words(s: str, n: int) -> str:
    return " " + " ".join(s.split()[:n]) + " "


# After the ruling comes where else the narration is found, and what others said of it.
_CITES = re.compile(
    r"[.،؛;]?\s*(?:(?<!\S)و?أخرجه|(?<!\S)و?أخرج |(?<!\S)وهو في |(?<!\S)وهو عند |(?<!\S)و?رواه |(?<!\S)ورواية |(?<!\S)وفي الباب |(?<!\S)ويغني عنه |(?<!\S)وينظر|(?<!\S)وانظر|(?<!\S)انظر |(?<!\S)وسيأتي|(?<!\S)وسيرد|(?<!\S)وقد سلف|(?<!\S)وسلف |(?<!\S)و?صححه|(?<!\S)و?حسنه|(?<!\S)وقال (?!الحافظ في التقريب)|(?<!\S)(?<!كما )قال (?:الترمذي|الحاكم|الذهبي|النووي|الحافظ|البيهقي|الدارقطني|أحمد|أبو))"
)
_ASIDE = re.compile(r"\(\(.*?\)\)|قال \S+ \S+\s*:\s*\(\(.*?\)\)|قال [^:]{2,30}:\s*\(\(.*?\)\)", re.S)
_QUOTES = re.compile(r"(?<!\S)(?:و|ف|كما |ثم )?(?:قال|نقل|حكى)(?!\S)")


def own_words(v: str) -> str:
    """What the scholar says himself, before he cites books and other people."""
    v = _ASIDE.sub(" ", ar_bare(v))
    m = next((m for m in _CITES.finditer(v) if v[: m.start()].split()), None)
    return v[: m.start()] if m else v


def _concludes(v: str, rx: re.Pattern) -> bool:
    """Does he say this himself, anywhere in the note? Sentences that quote do not count."""
    for sentence in re.split(r"(?<=[^\d\s])\s*[.؛;](?=\s|$)", ar_bare(v)):
        quoted = _QUOTES.search(sentence)
        if rx.search(_plain(sentence[: quoted.start()] if quoted else sentence)):
            return True
    return False


# "Hasan" and the rest inside a man's name or a phrase about narrators, before
# punctuation is taken away: "its chain is hasan. Ibn 'Ajlan ..." is not "Hasan ibn".
_NAMES = re.compile(
    r"(?<!\S)(?:بن|ابن|أبو|أبي|عن) (?:حسن|صحيح|قوي|جيد|ثابت|محفوظ)(?!\S)|(?<!\S)(?:حسن|قوي|ثابت|محفوظ) بن(?!\S)|(?<!\S)ثابت البناني"
    r"|(?<!\S)رجال (?:ال)?(?:صحيح|شيخين|بخاري|مسلم)(?![\u0621-\u064a])|(?<!\S)(?:حسن|ضعيف|جيد|صالح) (?:الحديث|الرأي)(?![\u0621-\u064a])"
)
_NARRATORS_STANDARD = re.compile(r"(?:فهو|فهي|وهو|وهي|فهما|فهم) على شرط ابن حبان|باقي (?:رجاله|رجال الإسناد|السند)[^.،]{0,20} على شرط \S+")
_NOT_TO_STANDARD = re.compile(r" (?:ليس|وليس|فليس|لا|ما)(?: (?!وهو|فهو|لكنه|وهذا)\S+){0,5} علي شرط")
_BUT_FLAWED = re.compile(r" علي شرط\S*(?: \S+){0,2}? (?:ولكنه|لكنه|ولكن|لكن|وهو|بل|الا انه|غريب) (?:\S+ ){0,2}?(?:منكر|شاذ|ضعيف|واه|موضوع|منقطع|مرسل) | وعلته | وجدت له عله ")
_NO_FLAW = re.compile(r" (?:لا اعلم|ولا اعلم|ليس|وليس|ليست|وليست|لا يعلم|ولا يعرف)(?: \S+)? عله | عله (?:مهدره|غير قادحه|لا تقدح|لا تضر|ليست بقادحه) ")
_FORGED = re.compile(r" (?:الذي وضع|وضع هذا|وضعه|من وضع|المتهم بوضعه) ")


def _plain(t: str) -> str:
    t = _NARRATORS_STANDARD.sub(" ", _NAMES.sub(" ", re.sub(r'[\s"\u00ab\u00bb\u201c\u201d]+', " ", ar_bare(t))))
    return f" {ar_norm(t)} "


def _class_of(text: str, full: str) -> str | None:
    """`text` is what the scholar says before citing others, `full` the whole note."""
    whole, head = _words(_plain(text), 60), _words(_plain(_CUT.split(text, maxsplit=1)[0] or text), 14)
    if not whole.strip() or re.search(r" (?:لم يحكم عليه|سكت عنه|سكت عليه|لم يتكلم عليه الذهبي) ", head):
        return None
    if _FORGED.search(whole):
        return "mawdu"
    found = None
    for cls, rx in _FIRST:
        m = rx.search(head)
        if m and (found is None or m.start() < found[0]):
            found = (m.start(), cls)
    m = _NOT_TO_STANDARD.search(head)
    if m and (found is None or m.start() <= found[0]):  # an objection to someone's praise, not a grade of its own
        return "daif" if re.search(r" (?:واه|ضعيف|منكر|شاذ|منقطع) ", whole) else None
    if _BUT_FLAWED.search(whole) and not _NO_FLAW.search(whole):
        return "daif"
    sound = _concludes(full, _SOUND_ITSELF) or bool(_SOUND_HERE.search(whole))
    fair = _concludes(full, _FAIR_ITSELF) or bool(_FAIR_HERE.search(whole))
    if re.match(r" (?:رجال|رجاله|رواته|اسناده رجاله|رجال اسناده) ", head):
        # Reliable men are not yet a sound chain; a stated break in it is a ruling.
        if sound or fair:
            return "sahih" if sound else "hasan"
        return "daif" if re.search(r" (?:انه|لكنه|وهو|فيه) (?:منقطع|مرسل|معضل|معلول|انقطاع|انقطاعا) ", head) else None
    cls = found[1] if found else None
    if cls is None and re.search(r" (?:معلول|له عله|فيه عله) ", head) and not _NO_FLAW.search(head):
        cls = "daif"
    if cls not in ("sahih", "hasan_sahih") and sound:  # "weak chain ... but the hadith is sound"
        return "sahih"
    return "hasan" if cls in (None, "daif", "daif_jiddan") and fair else cls


def classify_ar(v: str) -> str | None:
    v = (v or "").strip()
    own = own_words(v)
    cls = _class_of(own, v)
    return cls if cls or own == ar_bare(v) else _class_of(v, v)


# --- Combining scholars ---------------------------------------------------


def combine(classes: list[str]) -> tuple[int, str, bool]:
    """(tier, headline class, unanimous?) from the verdicts of independent scholars.

    Tier 1 sahih, 2 hasan, 3 scholars differ on whether it is acceptable, or accept
    only part of it,
    4 da'if, 5 very weak or fabricated. When scholars agree it is acceptable but
    not on the degree, the majority wins and a tie takes the lower degree.
    """
    acc = [c for c in classes if c in ACCEPTED]
    weak = [c for c in classes if c in WEAK]
    if (acc and weak) or "partial" in classes:
        return 3, "differ", set(classes) == {"partial"}
    pool = acc or weak
    # First the group (sahih and hasan sahih count together), then the wording within it.
    group = {c: (1 if c in ("sahih", "hasan_sahih") else 2 if c == "hasan" else 4 if c == "daif" else 5) for c in pool}
    votes = [group[c] for c in pool]
    tier = max(set(votes), key=lambda g: (votes.count(g), g))  # a tie takes the lower group
    inside = [c for c in pool if group[c] == tier]
    head = max(set(inside), key=lambda c: (inside.count(c), ORDER.index(c)))
    return tier, head, len(set(pool)) == 1


# --- A ruling that accepts only part of a narration ------------------------

_BUT = r"(?:دون|(?:سوي|عدا) (?:قوله|قولها|قول|ذكر|جمله|الجمله|الشطر|لفظ|لفظه|زياده)|بزياده|بلفظ|المرفوع منه|الموقوف منه|الا (?:قوله|قولها|قول|ذكر|جمله|الجمله|الشطر|لفظ|لفظه|زياده|في|\\S+ فانه))"
_GOOD = r"(?:صحيح|حسن|صح|صحت|ثابت|محفوظ)(?:ه|ا)?"
_PIECE = (
    r"(?:قوله|قولها|قول|ذكر|زياده|الزياده|متنه|اصله|الشطر|شطره|الجمله|جمله|جملته|اوله|اخره|بعضه|بعض|اكثره|سايره|باقيه|وباقيه|المرفوع|والمرفوع|القصه|لفظ|الدعاء|ما بعده|ما قبله)"
)
_PART_BAD = re.compile(r" (?:لكن|ولكن|لكنه|الا ان|غير ان|وقوله|وقولها|قوله|ورواية|والزياده) (?:\S+ ){0,13}?(?:ف|ب|فهو |فهي |فانه |فانها )?(?:شاذ|منكر|مدرج|مدرجا|وهم|خطا|لا يصح|لم يصح|لا يثبت)(?:ه)? (?!من النساخ)| في (?:متنه|بعض الفاظه|اخره|اوله) (?:وهم|خطا|نكاره|شذوذ) ")
_SHORT_EXCEPT = re.compile(rf" (?:{_GOOD}|ضعيف)(?: \S+){{0,3}}? الا (?!ان |انه |انها |من |هذا |ما )")
_PART_BACKED = re.compile(r" (?:و)?لبعضه (?:شواهد|شاهد|متابع)| توبع علي بعضه | (?:المرفوع|والمرفوع)(?: منه| من الحديث)? (?:صحيح|حسن)| (?:و)?اصل الحديث (?:صحيح|حسن|ثابت) | (?:و)?صح(?: مختصرا| نحوه| اوله| اخره)? دون ")
_PART_GOOD = re.compile(rf" {_PIECE}(?: \S+){{0,6}}? (?:ف)?{_GOOD} ")
_IN_CHAIN = re.compile(r"[،,.؛]?\s*(?:وهذا (?:إسناد|الإسناد|سند)|وهو إسناد|وإسناد هذا).*?(?=(?:إلا أن قوله|غير أن قوله|لكن قوله|دون قوله|والمرفوع)|$)", re.S)


_QUOTED = re.compile(r'"[^"]{0,250}"|\u00ab[^\u00bb]{0,250}\u00bb')
# "But his words 'Habib ibn Abi Thabit' are a slip" is about the chain, not the text.
_NAME_SLIP = re.compile(
    r"(?:إلا أن|غير أن|لكن|ولكن|قد وهم في|(?<=[.،؛]))\s*(?:و|في )?قوله(?: فيه| هنا)?:?\s*[\"\u00ab]?(?:عبد|عبيد|ابن|أبو|أبي|عن|حدثنا|حدثني|أخبرنا|أخبرني|سمعت|البجلي|حبيب بن)\s[^.]*"
    r"|(?:و|لكن )?قوله في (?:هذا )?(?:الإسناد|السند)[^.]*|وهم في قوله: (?:عبد|ابن|أبو|أبي) [^.]*"
)
_STAGE = re.compile(r"(?:^|(?<=\s))(?:و?إلى (?:قوله|نهاي[ةه]|آخر|هنا|هذا)|(?:و|أما |فأما )باقي الحديث)")


def _by_stages(v: str) -> str | None:
    """"Up to his words '...' its chain is sahih, and to the end of the hadith weak"."""
    bare = _QUOTED.sub(" ", ar_bare(v))
    cuts = [m.start() for m in _STAGE.finditer(bare)] + [len(bare)]
    parts = [re.sub(r"^[^:]{0,60}:[\s:]*", "", bare[a:b]) for a, b in zip(cuts, cuts[1:]) if b - a > 24]
    classes = [classify_ar(p) for p in parts]
    if not classes or None in classes:
        return None
    if len(classes) == 1:  # nothing said about the rest of it
        return "partial" if classes[0] in ACCEPTED else classes[0]
    return "partial" if len({c in ACCEPTED for c in classes}) == 2 else max(classes, key=ORDER.index)


def classify_ruling(v: str) -> str | None:
    """The class of a printed ruling, or "partial" where the scholar accepts one
    part of the text and not another: "sahih except for his words ...", "weak, but
    the first half of it is sound". What he says of this one chain ("a sound
    hadith, though this chain is broken") does not make a ruling partial."""
    if re.match(r"\s*إلى (?:قوله|هنا|هذا)", v or ""):
        return _by_stages(v)
    cls = classify_ar(v)
    if cls is None:
        return "hasan" if re.match(r" (?:اسناده )?لا باس به ", _words(ar_norm(v), 6)) else None
    bare = _NAME_SLIP.sub(" ", ar_bare(v))
    note = _words(_plain(_QUOTED.sub(" ", bare)), 60)
    said = _IN_CHAIN.sub(" ", own_words(_QUOTED.sub(" ", bare)))
    first = re.split(r"(?<=[^\d])[.؛;](?=\s|$)|(?<=[^\d])[،,](?=\s)", said, maxsplit=1)[0]
    head, lead = _words(_plain(said), 34), _words(_plain(first), 14)
    if cls in ACCEPTED:
        rest = ar_norm(said[len(first) :]) + " "
        if re.search(rf" {_BUT} ", lead) or _SHORT_EXCEPT.match(lead) or re.search(r" الا ان قوله (?:\S+ ){0,9}?(?:انفرد|تفرد) ب", head) or re.match(r"\s*(?:دون|سوي|الا قوله|لكن قوله|بلفظ) ", rest) or _PART_BAD.search(head) or re.search(rf" (?:و|لكن |ولكن )?(?:ال)?حديث {_GOOD} بلفظ ", note):
            return "partial"
        return cls
    if re.match(r" اسناده ", head) and re.search(rf" (?:لكن|ولكن) الحديث {_SOUND} بلفظ ", note):
        return "partial"
    if re.search(r" (?:بهذا (?:اللفظ|السياق|التمام)|من قوله|من فعله|وقفه|موقوفا?|ارساله|وصح بلفظ|والحديث صحيح بلفظ) ", head) and not re.search(r" وباقيه ", head):
        return cls  # sound in other words, or as someone else's words: not as it stands here
    if _SHORT_EXCEPT.match(head) or _PART_GOOD.search(head) or _PART_BACKED.search(note) or re.search(rf" (?:دون|الا) (?:\S+ ){{0,14}}?(?:ف|فهو |فهي )?{_GOOD} (?!بن )", head) or re.search(rf" وهو {_GOOD} دون ", head) or re.search(r" (?:لكن|ولكن|و)(?: ?صح)? منه ", head):
        return "partial"  # weak as a whole, with a part that is sound
    return cls


_WORDING = [
    (r"اسناداه صحيحان", "Both its chains are sahih"), (r"متواتر", "Sahih, mass-transmitted"), (r"حسن صحيح", "Hasan Sahih"), (r"صحيح لغيره|صحيح ب(?:ما قبله|شواهده|طرقه|مجموع)", "Sahih because of supporting reports"),
    (r"حسن لغيره|حسن ب(?:ما قبله|شواهده|طرقه|مجموع)", "Hasan because of supporting reports"), (r"ضعيف الاسناد جدا|اسناده ضعيف جدا", "Its chain is very weak"),
    (r"صحيح الاسناد|اسناده صحيح|اسناد صحيح", "Its chain is sahih"), (r"حسن الاسناد|اسناده حسن|اسناد حسن", "Its chain is hasan"), (r"اسناده قوي", "Its chain is strong"),
    (r"اسناده جيد", "Its chain is good"), (r"لا باس به", "No harm in it (acceptable)"), (r"ضعيف الاسناد|اسناده ضعيف|سنده ضعيف|اسناد ضعيف", "Its chain is weak"),
    (r"ضعيفه? جدا", "Very weak"), (r"موضوع", "Fabricated"), (r"باطل", "False"), (r"منكر", "Munkar (contradicts reliable reports)"),
    (r"شاذ", "Shadh (at odds with better reports)"), (r"متفق عليه", "Agreed upon by al-Bukhari and Muslim"), (r"مرسل", "Mursal (the link to the Prophet is missing)"),
    (r"منقطع", "Its chain is broken"), (r"صحيح", "Sahih"), (r"حسن", "Hasan"), (r"ضعيف", "Da'if"),
]
_WORDING = [(re.compile(rf" (?:و|ب|ف)?(?:ال)?(?:{p}) "), en) for p, en in _WORDING]


def in_english(v: str, cls: str | None) -> str:
    """A short English rendering of a printed ruling. The Arabic is always shown
    beside it, and a ruling that does not fit a fixed phrase only gets its class."""
    clause = re.split(r"[،,؛;.]|وهذا (?:إسناد|الإسناد|سند)", v)[0]
    head = _words(ar_norm(clause), 12)
    if cls is None:  # not a ruling on soundness, but still worth reading
        kind = [(r"مقطوعا?", "A Successor's words"), (r"موقوفا?", "A Companion's words"), (r"رجاله ثقات", "Its narrators are reliable"), (r"رجاله", "On its narrators")]
        return next((en for p, en in kind if re.match(rf" (?:\S+ )?{p} ", head)), "")
    head = _words(_plain(clause), 12)
    hits = [(m.start(), -len(m.group(0)), en) for rx, en in _WORDING if (m := rx.search(head))]
    said = min(hits)[2] if hits else LABEL.get(cls or "", "")
    if cls in ACCEPTED | WEAK and said and (classify_en(said) in ACCEPTED) != (cls in ACCEPTED):
        said = LABEL[cls]
    if cls == "partial":
        said = f"{said}, except for part of it" if said else LABEL["partial"]
    if re.search(r" (?:موقوفا?|من قوله) ", head):
        said += ", as a Companion's words"
    elif re.search(r" مقطوعا? ", head):
        said += ", as a Successor's words"
    return said
