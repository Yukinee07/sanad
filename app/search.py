"""Finding narrations for a question.

Four independent signals propose candidates: closeness in meaning to the
English text, shared words, closeness in meaning to the Arabic (which also
makes questions in other languages work), and closeness to a scholar's
explanation of the narration. A cross-encoder then reads the question against
the best candidates. Relevance decides whether a narration is shown;
authenticity decides the order in which it is shown.
"""

from __future__ import annotations

import difflib
import json
import re
import threading
from collections import OrderedDict
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np

from app import fatwas, glossary, known, malay, store
from app.asked import Asked
from app.embed import MODELS, Embedder
from app.rerank import Reranker
from app.same import fold
from app.text import ar_bare, ar_index_text, ar_norm, ar_query_terms, clean_question, en_fold, en_index_text, is_arabic, is_urdu, passages, ur_query_terms

READ = 110  # candidates the cross-encoder reads
LONG = 9  # words: from here on a question tells a story, and the small reading model loses the point of it
SHELF = 700  # most narrations one question can bring up
MODEL = json.loads((Path(__file__).parent / "relevance.json").read_text())
SHOW, SURE, LIB_SHOW = MODEL["show"], MODEL["sure"], MODEL["library"]
SURE_LONG = MODEL["sure_long"]  # so are questions that tell a story
SURE_OTHER = MODEL["sure_other"]  # questions in other languages are read less exactly
UNREAD_UR = 0.3
SURE_UR = MODEL["sure_ur"]  # questions in Urdu are read against the narrations in Urdu
DIRECT = 0.97  # the words typed are in the narration, or name it
# How sure it is that a question asks the same as one on the list of common questions,
# given how close the two are. Set below what was measured when the list was first written.
ASKED = {"en": ((0.62, 0.65, 0.70, 0.75, 0.80, 0.90), (0.0, 0.70, 0.80, 0.86, 0.90, 0.95)), "other": ((0.67, 0.70, 0.75, 0.80, 0.90), (0.0, 0.55, 0.80, 0.88, 0.94))}
CLEAR = 0.85  # from here on its narrations are what is quoted
_NAMED = r"(?:(?:al-?|the )?(?:sahih|sunan|jami.?|musnad|muwatta) (?:of )?(?:(?:imam|al|an|at|ad|ibn|abu|abi)[- ])*[a-z'`]+|(?:al-?)?bukh?aa?ri|tirmi[dz]h?i|abu da[wu]+o?o?d|nasa.?i|ibn maja?h|(?:al-?)?muwatta|riyad[a-z]* (?:as|us|al)[- ]?sali?hee?i?n|bulugh al[- ]maram|mishkat|al-adab al-mufrad)"
_IN_COLLECTION = re.compile(
    rf"^\W*(?:(?:give me |show me |find |any |some |all |the |a )*(?:hadiths?|hadees|ahadith|narrations?) )?(?:in |from |by |of )?(?P<a>{_NAMED}) (?:hadiths?|hadees|ahadith|narrations?)? ?(?:about|on|regarding|concerning|related to|for) (?P<about>.{{3,}})$"
    rf"|^\W*(?:(?:give me |show me |find |any |some |all |the |a )*(?:hadiths?|hadees|ahadith|narrations?) (?:about|on|regarding|concerning) )?(?P<topic>.{{3,}}?) (?:in|from|according to) (?P<b>{_NAMED})\W*$",
    re.I,
)
_COMPILER = re.compile(r"\b(?:bukh?aa?ri|tirmi[dz]h?i|abu da[wu]+o?o?d|nasa.?i|ibn maja?h|darimi|al.?albani|imam (?:muslim|malik|ahmad|ahmed|nawawi|shafi.?i|abu hanifa)|ibn hajar|nawawi)\b")
_HIS_LIFE = re.compile(r"\b(?:who (?:was|is|were)|when (?:did|was)|which year|what year|where (?:was|is|did)|born|die[ds]?|death|buried|biography|life (?:of|story)|teachers?|students?|how many hadith)\b")
_TERM = re.compile(r"^\W*(?:what (?:does|do|is|are) |meaning of |define |definition of )(?:a |an |the )?['\"]?(?:sahih|hasan|da.?if|isnad|sanad|matn|mawquf|marfu.?|mawdu.?|mutawatir|gharib|mursal|qudsi|hadiths?)['\"]?(?: hadiths?)?(?: means?)?\W*$")
SURE_ABSENT = MODEL["sure_absent"]  # a question about something the narrations never name needs a closer match

_PATTERN = frozenset("haram halal allowed permissible forbidden sin sinful islam islamic muslim muslims ok okay wrong bad good permitted lawful unlawful".split())
ALIASES = {
    "bukhari": "bukhari|bukhaari|bukhary|sahih bukhari|sahih al bukhari",
    "muslim": "muslim|sahih muslim",
    "abudawud": "abu dawud|abu dawood|abu daud|abu dawd|abu dawoud|abudawud|abi dawud|sunan abi dawud|sunan abu dawud",
    "tirmidhi": "tirmidhi|tirmizi|tirmidi|tirmithi|jami at tirmidhi|jami al tirmidhi|jami tirmidhi|sunan at tirmidhi|sunan tirmidhi",
    "nasai": "nasai|nasa i|nisai|nasaai|sunan an nasai|sunan al nasai|sunan nasai|sunan an nasa i",
    "ibnmajah": "ibn majah|ibn maja|ibnmajah|sunan ibn majah|sunan ibn maja",
    "malik": "malik|muwatta|muwatta malik",
    "ahmad": "ahmad|ahmed|musnad ahmad|musnad ahmed",
    "darimi": "darimi|sunan darimi|sunan ad darimi|sunan al darimi",
    "adab": "adab|adab al mufrad|al adab al mufrad",
    "shamail": "shamail|shama il|shamail muhammadiyah|shamail tirmidhi",
    "riyadussalihin": "riyad|riyad as salihin|riyad us saliheen|riyad as saliheen|riyadussalihin|riyad al salihin|riyadh as saliheen|riyadh us saliheen",
    "bulugh": "bulugh|bulugh al maram|bulughul maram",
    "mishkat": "mishkat|mishkat al masabih|mishkatul masabih",
    "nawawi40": "nawawi|nawawi 40|40 nawawi|forty nawawi|40 hadith nawawi|40 hadith an nawawi|forty hadith nawawi|nawawi forty|nawawi 40 hadith|an nawawi 40|40 hadith|forty hadith",
    "qudsi40": "qudsi|hadith qudsi|40 qudsi|40 hadith qudsi|forty hadith qudsi",
}
ALIASES_AR = {
    "bukhari": "(?:صحيح )?(?:ال)?بخاري", "muslim": "(?:صحيح )?مسلم", "abudawud": "(?:سنن )?اب[وي] داو?ود", "tirmidhi": "(?:جامع |سنن )?(?:ال)?ترمذي", "nasai": "(?:سنن )?(?:ال)?نسا[يء]ي?",
    "ibnmajah": "(?:سنن )?ابن ماجه", "malik": "(?:ال)?موطا(?: مالك)?|مالك", "ahmad": "(?:مسند )?احمد|المسند", "darimi": "(?:سنن )?(?:ال)?دارمي", "adab": "الادب المفرد",
    "shamail": "الشمايل(?: المحمديه)?", "riyadussalihin": "رياض الصالحين", "bulugh": "بلوغ المرام", "mishkat": "(?:ال)?مشكاه(?: المصابيح)?", "nawawi40": "(?:الاربع[وي]ن )?(?:ال)?نوو[يه]ه?",
}
_REF = [(cid, re.compile(rf"^(?:(?:hadith|hadeeth|hadis|hadits)\s+)?(?:(?:al|at|an|ad|as) )?(?:{names})\s*(?:hadith|no|number|#|:)?\s*(\d+)\s*([a-z])?$")) for cid, names in ALIASES.items()]
_REF_AR = [(cid, re.compile(rf"^(?:(?:ال)?حديث |رواه |اخرجه )*(?:{names}) (?:(?:حديث|رقم|برقم|ح) )*(\d+)$")) for cid, names in ALIASES_AR.items()]
_DIGITS = str.maketrans("٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹", "01234567890123456789")


# Chapter titles that say what matters about a subject, for good or for ill.
_MAIN_EN = re.compile(
    r"\b(?:virtues?|superiority|superior|excellen\w+|merits?|best|obligat\w+|importan\w+|rewards?|encourag\w+|exhort\w+|enjoin\w*|honou?r\w*|dutiful\w*|kindness|rights?"
    r"|warnings?|prohibit\w+|forbid\w+|stern|severe|sins?|punishment|abandon\w*|neglect\w*)\b"
)
_MAIN_AR = re.compile("فضل|فضايل|فضيل|وجوب|فرض|ثواب|ترغيب|حث|حق|بر|تعظيم|تحريم|تغليظ|تشديد|وعيد|ترهيب|اثم|عقوب|ترك")


def skeleton(w: str) -> str:
    """The consonants of a word. Arabic names are written with whatever vowels the
    writer hears: Qurayza, Quraiza, Quraydhah."""
    s = re.sub(r"[aeiouy'w]|(?<=.)h", "", w.replace("dh", "z").replace("ph", "f").replace("ck", "k")).replace("q", "k").replace("c", "k")
    return re.sub(r"(.)\1+", r"\1", s)


def weigh(m: dict, x: np.ndarray, lang: str, words: int = 0) -> np.ndarray:
    """Chance that a narration truly bears on the question. The weights were fitted
    on hand-labelled questions (pipeline/fit_relevance.py)."""
    kind = {"en": "", "ur": "_ur"}.get(lang, "_other")
    full, part = m["read_long" if lang == "en" and words >= LONG else "read" + kind], m["unread" + kind]
    read = ~np.isnan(x[:, -1])
    z = np.zeros(len(x))
    z[read] = x[read] @ np.array(full["w"]) + full["b"]
    z[~read] = x[~read, :-1] @ np.array(part["w"]) + part["b"]
    p = 1 / (1 + np.exp(-z))
    if lang == "ur":  # one that was not read may be shown, but does not come before those that were
        p[~read] = np.minimum(p[~read], UNREAD_UR)
    return p


@dataclass
class Result:
    query: str
    lang: str
    read_as: str = ""  # the question as it was searched for: Latin-letter Urdu is read in English
    translated: str = ""  # a question in Malay, as a program put it into English
    exact: str | None = None
    no_such: dict | None = None  # a reference such as "bukhari 99999" to a number the book does not have
    respelt: dict[str, str] = field(default_factory=dict)  # words read in another spelling: qurayza -> quraiza
    items: list[dict] = field(default_factory=list)  # one per distinct narration, most relevant first
    library: list[dict] = field(default_factory=list)
    fatwas: dict[str, list[tuple[int, float]]] = field(default_factory=dict)  # by language: (fatwa, how sure it is that it answers the question)
    confident: bool = False
    sure: float = SURE  # how likely a narration must be to count as an answer to this question
    only: str = ""  # the collection the question asks for: "hadith in Bukhari about prayer"
    absent: list[str] = field(default_factory=list)  # words of the question that no narration uses
    topic: bool = False  # nothing but one topic was asked for
    books: list[dict] = field(default_factory=list)  # whole books on the topic, when the question is just a topic


class Urdu:
    """The narrations in Urdu, as people translated them."""

    def __init__(self) -> None:
        self.vec = np.load(store.BUILD / "vec_urdu.npy").astype(np.float32)
        ids = np.load(store.BUILD / "vec_urdu_ids.npy")
        self.starts = np.flatnonzero(np.r_[True, ids[1:] != ids[:-1]])
        self.ends, self.ids = np.r_[self.starts[1:], len(ids)], ids[self.starts]
        self.row = {int(i): k for k, i in enumerate(self.ids)}

    def passage(self, i: int, part: int) -> str:
        ps = passages(store.db().execute("SELECT search FROM ux.urdu WHERE hadith_id=?", (i,)).fetchone()[0])
        return ps[min(part, len(ps) - 1)]

    @staticmethod
    def words(q: str, k: int = 500) -> dict[int, float]:
        if not (terms := ur_query_terms(q)):
            return {}
        sql = "SELECT rowid, -bm25(ur_fts) s FROM ux.ur_fts WHERE ur_fts MATCH ? ORDER BY s DESC LIMIT ?"
        return {r[0]: r[1] for r in store.db().execute(sql, (" OR ".join(f'"{t}"' for t in terms), k))}


class Engine:
    def __init__(self) -> None:
        b = store.BUILD
        self.vec = np.load(b / "vec_english.npy").astype(np.float32)
        self.vec_ids = np.load(b / "vec_english_ids.npy")
        self.vec_m = np.load(b / "vec_english_m.npy").astype(np.float32)  # the same passages through the multilingual model
        assert len(self.vec_m) == len(self.vec), "vec_english_m.npy is out of step: run pipeline.embed_corpus"
        self.xvec = np.load(b / "vec_explained.npy").astype(np.float32)
        self.xvec_ids = np.load(b / "vec_explained_ids.npy")
        self.mean = np.load(b / "vec_meanings.npy").astype(np.float32)
        self.mean_ids = np.load(b / "vec_meanings_ids.npy")
        with ThreadPoolExecutor(4) as pool:  # reading the models is most of the start-up time
            en = pool.submit(Embedder, "arctic-m-v2", threads=6)
            multi = pool.submit(Embedder, "bge-m3", threads=6, max_len=128)
            cross = pool.submit(Reranker, "minilm-l6", threads=8)
            mcross = pool.submit(Reranker, "mminilm-l12", threads=8)
            self.en, self.multi, self.cross, self.mcross = en.result(), multi.result(), cross.result(), mcross.result()
        self.fatwas = fatwas.Finder() if fatwas.ready() else None
        self.urdu = Urdu() if (b / "urdu.db").exists() and (b / "vec_urdu.npy").exists() else None
        self.malay: malay.Malay | None = None  # read when the first question in Malay comes in
        self.used: dict[str, int] = {}
        self.asked = Asked(self.en, self.multi, self.gloss)
        self.lock = threading.Lock()  # one question at a time keeps every core on it
        c = store.db()
        rows = c.execute("SELECT id, slug, coll, tier, group_id, source_id, type_no, text_en <> '' has_en, coalesce(flags, '') LIKE '%chain%' note FROM hadith").fetchall()
        n = max(r["id"] for r in rows) + 1
        self.by_slug = {r["slug"]: r["id"] for r in rows}
        self.tier, self.group = np.full(n, 6, np.int8), np.full(n, -1, np.int64)
        self.coll = np.empty(n, dtype=object)
        # type -1: whose words these are is not known
        self.type_no, self.has_en, self.derived = np.full(n, -1, np.int8), np.zeros(n, bool), np.zeros(n, bool)
        self.note = np.zeros(n, bool)  # only records another chain of the narration before it
        self.by_group: dict[int, list[int]] = {}
        for r in rows:
            i = r["id"]
            self.tier[i], self.coll[i], self.has_en[i] = r["tier"], r["coll"], r["has_en"]
            self.derived[i], self.note[i] = r["source_id"] is not None, r["note"]
            if r["type_no"] is not None:
                self.type_no[i] = r["type_no"]
            if r["group_id"] is not None:
                self.group[i] = r["group_id"]
                if r["source_id"] is None:
                    self.by_group.setdefault(r["group_id"], []).append(i)
        self.explains: dict[int, list[int]] = {}
        self.chapter_en = {r[0]: en_index_text(r[1]) for r in c.execute("SELECT id, chapter_en FROM hadith WHERE chapter_en <> '' AND source_id IS NULL")}
        self.chapter_ar = {r[0]: ar_index_text(r[1]) for r in c.execute("SELECT id, chapter_ar FROM hadith WHERE chapter_ar <> '' AND source_id IS NULL")}
        self.explained = {r[0] for r in c.execute("SELECT hadith_id FROM sx.explain_link WHERE score >= 0.85")}
        for r in c.execute("SELECT l.explain_id e, l.hadith_id h FROM sx.explain_link l JOIN hadith h ON h.id=l.hadith_id WHERE h.source_id IS NULL"):
            self.explains.setdefault(r["e"], []).append(r["h"])
        words = {r["kg_id"]: (frozenset(r["words"].split()), frozenset(map(int, r["tellers"].split()))) for r in c.execute(
            "SELECT t.kg_id, t.words, t.tellers FROM lib.telling t WHERE t.kg_id IN (SELECT kg_id FROM hadith WHERE kg_id IS NOT NULL)")}
        self.tell, self.who = {}, {}  # what an entry tells, and which Companion tells it
        for r in c.execute("SELECT id, kg_id FROM hadith WHERE kg_id IS NOT NULL"):
            self.tell[r["id"]], self.who[r["id"]] = words.get(r["kg_id"], (frozenset(), frozenset()))
        self.copies: dict[int, list[int]] = {}  # an anthology's copies of a narration stand behind it
        for r in rows:
            if r["source_id"] is not None:
                self.copies.setdefault(r["source_id"], []).append(r["id"])
        self.coll_rank = {cid: k for k, cid in enumerate(store.collections())}
        self.core_groups = np.array([g in self.by_group for g in self.mean_ids.tolist()])
        # words seen in the translations, to tell an English question from, say, an Indonesian one
        self.vocab = {r[0] for r in c.execute("SELECT word FROM sx.vocab")}
        # the reading model's word list: China and coffee are words, even if no narration has them
        listed = json.loads((MODELS / "minilm-l6" / "tokenizer.json").read_text(encoding="utf-8"))["model"]["vocab"]
        self.english = {w for w in listed if w.isalpha() and len(w) > 2}
        self.sound: dict[str, list[str]] = {}
        for w in self.vocab:
            self.sound.setdefault(skeleton(w), []).append(w)
        starts = np.flatnonzero(np.r_[True, self.vec_ids[1:] != self.vec_ids[:-1]])
        self.starts, self.ends, self.doc_ids = starts, np.r_[starts[1:], len(self.vec_ids)], self.vec_ids[starts]
        self.row = {int(i): k for k, i in enumerate(self.doc_ids)}
        self.meaning_row = {int(k): j for j, k in enumerate(self.mean_ids)}
        self.cache: OrderedDict[str, Result] = OrderedDict()

    def language(self, q: str) -> str:
        """en, ar, or other. English has its own reading model, the rest share one."""
        if is_arabic(q):
            return "other" if glossary.NOT_ARABIC.search(q) else "ar"
        words = [w for w in en_index_text(q).split() if len(w) > 1 or w == "i"]
        if not words or not en_fold(q).isascii() or any(w in glossary.FOREIGN for w in words):
            return "other"
        if any(w in glossary.ENGLISH for w in words):
            return "en"
        return "en" if sum(w in self.vocab or w in glossary.SYN for w in words) >= len(words) / 2 else "other"

    def closeness(self, q: str, texts: list[str], lang: str) -> np.ndarray:
        """How directly each text answers the question."""
        return (self.cross if lang == "en" else self.mcross).score(self.gloss(q), texts)

    def uses(self, word: str) -> int:
        """How many translations use a word, counted up to 60."""
        if word not in self.used:
            t = en_index_text(word)
            q = "SELECT count(*) FROM (SELECT 1 FROM sx.en_fts WHERE en_fts MATCH ? LIMIT 60)"
            self.used[word] = store.db().execute(q, (f'"{t}"',)).fetchone()[0] if t else 0
        return self.used[word]

    def gloss(self, q: str) -> str:
        return glossary.gloss(q, lambda w: self.uses(w) < 40)

    def absent(self, q: str, lang: str, plain: set[str] = frozenset()) -> tuple[list[str], float]:
        """Words of the question that no narration uses, nor any listed word for the
        same thing, and what share of the question they are: what the narrations
        cannot be asked about directly. `plain` are words whose narration is known."""
        if lang == "en":
            parts = glossary.parts(q, self.uses)
            gone = [w for w, alts in parts if en_index_text(w) not in plain and not any(self.uses(a) for a in alts)]
        elif lang == "ar":
            has = lambda t: store.db().execute("SELECT 1 FROM sx.ar_fts WHERE ar_fts MATCH ? LIMIT 1", (f'"{t}"',)).fetchone()  # noqa: E731
            parts = [(w, t[0]) for w in ar_bare(q).split() if (t := ar_query_terms(w))]
            gone = [w for w, t in parts if ar_norm(w) not in plain and not has(t)]
        else:
            return [], 0.0
        return gone, len(gone) / max(1, len(parts))

    def known_word(self, w: str) -> bool:
        t = en_index_text(w)
        return w.lower() in self.english or any(t in known for known in (self.vocab, glossary.ENGLISH, glossary.STOP, glossary.SYN, glossary.SAID, glossary.URDU)) or t.rstrip("s") in self.vocab or bool(t and self.uses(t))

    def respell(self, q: str) -> tuple[str, dict[str, str]]:
        """A word that no translation uses is read as the word it sounds like and
        nearly looks like, if there is one: praier, qurayza, shaaban."""
        found = {}
        for w in dict.fromkeys(re.findall(r"[A-Za-z][A-Za-z'`’‘-]{3,}", q)):
            t = en_index_text(w)
            if not t or " " in t or self.known_word(w):
                continue
            close = [(difflib.SequenceMatcher(None, t, v).ratio(), self.uses(v), v) for v in self.sound.get(skeleton(t), ()) if v[0] == t[0] and len(v) > 2]
            close = [c for c in close if c[0] >= 0.72]
            if close:
                found[w] = max(close, key=lambda c: (c[0] >= 0.8, c[1], c[0]))[2]
        for w, v in found.items():
            q = re.sub(rf"(?<![A-Za-z]){re.escape(w)}(?![A-Za-z])", v, q)
        return q, found

    # --- references such as "bukhari 1" -----------------------------------

    def reference(self, q: str) -> tuple[str | None, dict | None]:
        """(the narration a reference such as "Bukhari 1" stands for, or what is wrong with it)"""
        c = store.db()

        def look(cid: str, num: str, shown: str) -> tuple[str | None, dict | None]:
            r = c.execute("SELECT slug FROM hadith WHERE coll=? AND (num=? OR num=?) ORDER BY id LIMIT 1", (cid, num, num + "a")).fetchone()
            if r:
                return r[0], None
            last = c.execute("SELECT max(CAST(num AS INT)) FROM hadith WHERE coll=?", (cid,)).fetchone()[0]
            return None, {"coll": cid, "coll_name": store.collections()[cid]["name_en"], "num": shown, "last": last}

        q = q.translate(_DIGITS)
        if is_arabic(q):
            s = re.sub(r"\s+", " ", " ".join(ar_norm(w) if not w.isdigit() else w for w in re.findall(r"\d+|[^\W\d]+", ar_bare(q)))).strip()
            for cid, rx in _REF_AR:
                if (m := rx.match(s)) and cid != "malik":
                    return look(cid, m.group(1), m.group(1))
            return None, None
        plain = en_fold(q).replace("'", "").replace("`", "")
        # "hadith number 2010 of Bukhari" is Bukhari 2010
        plain = re.sub(r"^\W*(?:the )?(?:hadith |hadeeth |narration )?(?:number |num |no\.? |# ?)?(\d+ ?[a-z]?) (?:of|in|from) (?:the )?([a-z -]+?)\W*$", r"\2 \1", plain.strip())
        if m := re.match(r"^(?:al )?(?:muwatta malik|muwatta|malik) (?:book )?(\d+)(?: hadith)? (\d+)$", re.sub(r"\s+", " ", re.sub(r"[/,.:-]+", " ", plain)).strip()):
            return look("malik", f"{m.group(1)}/{m.group(2)}", f"{m.group(1)}, {m.group(2)}")
        s = re.sub(r"\s+", " ", re.sub(r"[^a-z0-9: ]+", " ", plain)).strip().replace(" : ", ":").replace(":", " ")
        for cid, rx in _REF:
            if (m := rx.match(s)) and cid != "malik":
                return look(cid, m.group(1) + (m.group(2) or ""), m.group(1))
        return None, None

    # --- candidates -------------------------------------------------------

    def _words(self, table: str, expr: str, k: int) -> dict[int, float]:
        weights = "2.0, 1.0" if table == "en_fts" else "1.0, 1.0"
        q = f"SELECT rowid, -bm25({table}, {weights}) s FROM sx.{table} WHERE {table} MATCH ? ORDER BY s DESC LIMIT ?"
        return {r[0]: r[1] for r in store.db().execute(q, (expr, k))}

    @staticmethod
    def _ranks(d: dict[int, float]) -> dict[int, int]:
        return {i: r for r, (i, _) in enumerate(sorted(d.items(), key=lambda x: -x[1]))}

    def _passage(self, i: int, part: int = 0) -> str:
        r = store.db().execute("SELECT text_en, narrator FROM hadith WHERE id=?", (i,)).fetchone()
        ps = passages(re.sub(r"\s+", " ", r["text_en"]))
        return ps[min(part, len(ps) - 1)]

    def _explained(self, j: int) -> str:
        i = int(self.xvec_ids[j])
        r = store.db().execute("SELECT title_en, explanation_en FROM sx.explain WHERE id=?", (i,)).fetchone()
        first = int(np.searchsorted(self.xvec_ids, i))
        ps = passages(re.sub(r"\s+", " ", r["explanation_en"]))
        return f"{r['title_en']} {ps[min(j - first, len(ps) - 1)]}"

    def _best(self, closeness: np.ndarray, k: int = 600) -> dict[int, float]:
        """The k closest narrations, given how close each one's best passage is."""
        return {int(self.doc_ids[j]): float(closeness[j]) for j in np.argpartition(-closeness, k)[:k]}

    def _in_urdu(self, q: str) -> tuple[list[int], np.ndarray, dict]:
        """The same seven numbers for a question in Urdu, taken from the narrations in Urdu.
        Where one has no Urdu, its English stands in, through the model that knows both."""
        u = self.urdu
        ask_m = self.multi.queries([q])[0]
        ask = self.en.queries([q])[0]
        sims, sims_m = u.vec @ ask_m, self.vec_m @ ask_m
        near_u, near_m = np.maximum.reduceat(sims, u.starts), np.maximum.reduceat(sims_m, self.starts)
        dense = {int(u.ids[j]): float(near_u[j]) for j in np.argpartition(-near_u, 600)[:600]}
        words, g = u.words(q), self.mean @ ask_m
        meaning: dict[int, float] = {}
        for j in np.argpartition(-np.where(self.core_groups, g, -1), 160)[:160]:
            for i in self.by_group.get(int(self.mean_ids[j]), ()):
                meaning[i] = float(g[j])
        lists = [(1.0, dense), (0.8, self._best(near_m)), (0.8, words), (0.3, meaning)]
        ranks = [(w, self._ranks(d)) for w, d in lists]
        rrf = {i: sum(w / (50 + r.get(i, 900)) for w, r in ranks) for i in set().union(*(d for _, d in lists))}
        ids = sorted(rrf, key=lambda i: (-rrf[i], i))[:SHELF]
        where, texts, top_w = {}, [], max(words.values(), default=1.0) or 1.0
        x = np.full((len(ids), 7), np.nan, np.float32)
        for k, i in enumerate(ids):
            row, mine, group = self.row.get(i), u.row.get(i), self.meaning_row.get(int(self.group[i]))
            if row is not None:
                where[i] = int(np.argmax(sims_m[self.starts[row] : self.ends[row]]))
            close_m = float(near_m[row]) if row is not None else 0.0
            x[k, :6] = near_u[mine] if mine is not None else close_m, words.get(i, 0.0) / top_w, g[group] if group is not None else 0.0, rrf[i] * 50, float(mine is not None), close_m
            if k < READ // 2 and (mine is not None or self.has_en[i]):
                texts.append((k, u.passage(i, int(np.argmax(sims[u.starts[mine] : u.ends[mine]]))) if mine is not None else self._passage(i, where.get(i, 0))))
        if texts:
            x[[k for k, _ in texts], 6] = self.mcross.score(q, [t for _, t in texts])
        return ids, x, {"g": g, "lang": "ur", "where": where, "ask": ask_m, "ask_m": ask_m}

    def features(self, q: str, lang: str = "", urdu: bool | None = None) -> tuple[list[int], np.ndarray, dict]:
        """Candidate narrations with the numbers the relevance model uses:

        closeness to the English text by the English model, shared words, closeness
        to the Arabic, standing in the combined ranking, closeness to a scholar's
        explanation, closeness to the English text by the multilingual model, and
        last the score of the reading model, for those that were read.
        """
        q = glossary.from_urdu(q) or q
        if self.urdu and (is_urdu(q) if urdu is None else urdu):
            return self._in_urdu(q)
        lang = lang or self.language(q)
        asked = ar_bare(q) if lang == "ar" else self.gloss(q)
        ask, ask_m = self.en.queries([asked])[0], self.multi.queries([asked])[0]
        sims, sims_m = self.vec @ ask, self.vec_m @ ask_m  # one number for each passage
        near, near_m = np.maximum.reduceat(sims, self.starts), np.maximum.reduceat(sims_m, self.starts)  # and for each narration
        dense, dense_m = self._best(near), self._best(near_m)
        words: dict[int, float] = {}
        if lang == "ar":
            if terms := ar_query_terms(q):
                words = self._words("ar_fts", " OR ".join(f'"{t}"' for t in terms), 500)
        elif expr := glossary.fts_query(q, self.uses):
            words = self._words("en_fts", expr, 500)
        g = self.mean @ ask_m
        meaning: dict[int, float] = {}
        for j in np.argpartition(-np.where(self.core_groups, g, -1), 160)[:160]:
            for i in self.by_group.get(int(self.mean_ids[j]), ()):
                meaning[i] = float(g[j])
        told: dict[int, tuple[float, int]] = {}  # narration -> (closeness, which passage of the explanation)
        close_x = self.xvec @ ask
        for j in np.argsort(-close_x)[:60]:
            for i in self.explains.get(int(self.xvec_ids[j]), ()):
                told.setdefault(i, (float(close_x[j]), int(j)))

        lists = [(1.0, dense), (0.8, dense_m), (0.8, words), (0.6, meaning), (0.8, {i: v for i, (v, _) in told.items()})]
        ranks = [(w, self._ranks(d)) for w, d in lists]
        rrf = {i: sum(w / (50 + r.get(i, 900)) for w, r in ranks) for i in set().union(*(d for _, d in lists))}
        ids = sorted(rrf, key=lambda i: (-rrf[i], i))[:SHELF]

        by_passage, where = sims if lang == "en" else sims_m, {}
        for i in ids:
            if (row := self.row.get(i)) is not None:
                a = self.starts[row]
                where[i] = int(np.argmax(by_passage[a : self.ends[row]]))
        x = np.full(len(ids), np.nan, np.float32)
        read = [k for k, i in enumerate(ids[: READ if lang == "en" else READ // 2]) if self.has_en[i]]
        if lang == "en" and len(q.split()) >= LONG:
            x[read] = -7.4  # what it gives on average: reading them changes nothing for the better here, and takes a second
        elif read:
            texts = [self._passage(ids[k], where.get(ids[k], 0)) for k in read]
            # the closest explanations are read too, and speak for the narrations they explain
            notes = sorted({told[ids[k]][1] for k in read if ids[k] in told}, key=lambda j: -float(close_x[j]))[:14]
            score = self.closeness(q, texts + [self._explained(j) for j in notes], lang)
            by_note = dict(zip(notes, score[len(texts) :].tolist()))
            for k, v in zip(read, score.tolist()):
                x[k] = max(v, by_note.get(told[ids[k]][1], -99.0) - 0.5) if ids[k] in told else v
        top_w = max(words.values(), default=1.0) or 1.0
        f = np.zeros((len(ids), 6), np.float32)
        for k, i in enumerate(ids):
            row, group = self.row.get(i), self.meaning_row.get(int(self.group[i]))
            f[k] = (
                near[row] if row is not None else 0.0, words.get(i, 0.0) / top_w, g[group] if group is not None else 0.0,
                rrf[i] * 50, told.get(i, (0.0, 0))[0], near_m[row] if row is not None else 0.0,
            )
        return ids, np.column_stack([f, x]), {"g": g, "lang": lang, "where": where, "ask": ask if lang == "en" else ask_m, "ask_m": ask_m}

    def quoted(self, q: str, lang: str) -> list[int]:
        """Narrations that hold the very words typed, for a question that is a quotation."""
        t = (ar_index_text(q) if lang == "ar" else en_index_text(q)).split()
        table, least, most = ("ar_fts", 3, 25) if lang == "ar" else ("en_fts", 5, 40)
        if len(t) < least or lang == "other":
            return []
        c = store.db()
        # the whole of it, or all but a word or two at either end, where a memory slips first
        tries = [(0, len(t))] + [(a, b) for a, b in ((1, len(t)), (0, len(t) - 1), (1, len(t) - 1), (2, len(t)), (0, len(t) - 2)) if b - a >= max(2 if lang == "ar" else least, 0.6 * len(t))]
        seen = lambda w: c.execute(f"SELECT count(*) FROM (SELECT 1 FROM sx.{table} WHERE {table} MATCH ? LIMIT 3000)", (f'"{w}"',)).fetchone()[0]  # noqa: E731
        rare = [np.log(60000 / (1 + seen(w))) for w in t]
        found: list[int] = []
        for a, b in tries:
            if sum(rare[a:b]) < (0.55 if lang == "ar" else 0.85) * sum(rare):
                continue  # what was left out was the point of it
            got = [r[0] for r in c.execute(f"SELECT rowid FROM sx.{table} WHERE {table} MATCH ? ORDER BY rowid LIMIT ?", ('body : "' + " ".join(t[a:b]) + '"', most + 1))]
            if len(got) <= (most if b - a == len(t) else 12):
                found += [i for i in got if i not in found]
            if len(found) >= 3:
                break
        return found

    # --- one topic, such as "prayer" ---------------------------------------

    def shares_a_word(self, q: str, listed: str, slugs: list[str]) -> bool:
        """Many questions are cut from one pattern ("is ... haram", "can i pray with ..."),
        and look alike whatever they are about. So a good part of the words must also be
        found, by themselves or by another word for the same thing, in the listed question
        or in its narrations."""
        parts = [alts for w, alts in glossary.parts(q, self.uses) if w not in _PATTERN]
        if not parts:
            return True
        said = [listed, *(r[0] for s in slugs if (r := store.db().execute("SELECT text_en FROM hadith WHERE slug=?", (s,)).fetchone()))]
        words = f" {en_index_text(' '.join(said))} "
        return sum(any(f" {en_index_text(a)}" in words for a in alts) for alts in parts) >= 0.4 * len(parts)

    def topic(self, q: str, lang: str) -> list[str]:
        """The words for the topic when the question is nothing but one topic."""
        if lang == "ar":
            return ar_query_terms(q) if len(ar_query_terms(q)) == 1 else []
        parts = glossary.parts(q, self.uses) if lang == "en" else []
        if not parts or any(not set(alts) & set(parts[0][1]) for _, alts in parts[1:]):
            return []
        w, alts = parts[0]
        plain = [a for a in alts if a == w or a not in glossary.SAID.get(w, ())]
        return plain if any(self.uses(a) for a in plain) else alts

    def filed(self, words: list[str], lang: str) -> list[int]:
        """Everything the compilers themselves placed under a heading on the topic,
        the headings that say little else first."""
        table = "ar_fts" if lang == "ar" else "en_fts"
        expr = "head : (" + " OR ".join(f'"{en_index_text(w) if lang == "en" else w}"' for w in words if w not in glossary.COMMON_STEM) + ")"
        if other := glossary.NOT_ABOUT.get(glossary.HEAD.get(words[0], "")) if lang == "en" else None:
            expr += " NOT head : (" + " OR ".join(f'"{x}"' for x in other) + ")"
        return [r[0] for r in store.db().execute(f"SELECT rowid FROM sx.{table} WHERE {table} MATCH ? ORDER BY bm25({table}, 1.0, 0.0), rowid", (expr,))]

    def standing(self, words: list[str], lang: str):
        """How central a narration is to a topic, where hundreds are equally relevant.
        The signs are other people's judgement, not ours: a compiler gave the topic a
        chapter ("The virtue of prayer") and placed it there, scholars chose it for
        explanation, al-Bukhari and Muslim both have it, or many collections do."""
        if lang == "ar":
            on, titles, main = re.compile("|".join(map(re.escape, words))), self.chapter_ar, _MAIN_AR
        else:
            on, titles, main = re.compile(r"\b(?:" + "|".join(re.escape(en_index_text(w)) for w in words) + r")(?:s|es)?\b"), self.chapter_en, _MAIN_EN

        def worth(ids: list[int]) -> float:
            colls = {self.coll[i] for i in ids}
            chapters = [t for i in ids if (t := titles.get(i)) and on.search(t)]
            return (
                0.1 * bool(chapters) + 0.3 * any(main.search(t) for t in chapters) + 0.15 * any(i in self.explained for i in ids)
                + 0.05 * len(colls & {"bukhari", "muslim"}) + 0.02 * min(5, len(colls) - 1)
            )

        return worth

    def books_on(self, words: list[str], lang: str) -> list[dict]:
        ok = []
        want = [f" {en_index_text(w) if lang == 'en' else w} " for w in words]
        for r in store.db().execute("SELECT b.*, k.name_en coll_name FROM books b JOIN collections k ON k.id=b.coll ORDER BY k.sort, b.first_id"):
            name = en_index_text(store.clean_heading(r["name_en"]) or "") if lang == "en" else ar_index_text(r["name_ar"] or "")
            other = glossary.NOT_ABOUT.get(glossary.HEAD.get(words[0], ""), ()) if lang == "en" else ()
            if any(w in f" {name} " or f"{w[:-1]}s " in f" {name} " for w in want) and not any(x in name for x in other):
                ok.append({"coll": r["coll"], "coll_name": r["coll_name"], "book": r["book_no"], "en": store.clean_heading(r["name_en"]), "ar": r["name_ar"], "n": r["n"]})
        return ok

    # --- the answer to one question ----------------------------------------

    def search(self, q: str, tongue: str = "") -> Result:
        """`tongue`: the language the visitor chose: en, ar, ur, ms, or nothing."""
        q = clean_question(q)
        key = f"{tongue}|{q.lower()}"
        with self.lock:
            if key in self.cache:
                self.cache.move_to_end(key)
                return self.cache[key]
            res = self._search(q, tongue)
            self.cache[key] = res
            if len(self.cache) > 100:
                self.cache.popitem(last=False)
            return res

    def chosen(self, q: str, tongue: str) -> str:
        """en, ar, ur, ms or other: what was chosen, unless the letters typed are not those of that language."""
        if is_arabic(q):
            return "ur" if tongue == "ur" or is_urdu(q) else "ar" if tongue == "ar" else self.language(q)
        return tongue if tongue in ("en", "ms") and en_fold(q).isascii() else self.language(q)

    def _search(self, q: str, tongue: str = "") -> Result:
        exact, no_such = self.reference(q)
        lang = self.chosen(q, tongue)
        urdu_text = lang == "ur" and self.urdu is not None
        res = Result(q, {"ur": "other", "ms": "other"}.get(lang, lang), exact=exact, no_such=no_such, read_as=q)
        if exact or no_such or not re.search(r"\w", q):
            return res
        if lang == "ms" and malay.here():
            self.malay = self.malay or malay.Malay()
            if said := self.malay.english(q):
                q, res.translated, res.lang = said, said, "en"
        if urdu := glossary.from_urdu(q):
            q, res.lang = urdu, "en"
        elif res.lang == "en" or q.isascii() and len(q.split()) <= 3:
            # One odd word looks foreign until it is read as "prayer" or "qunut". But if
            # other words still mean nothing after that, it is foreign: "combien faut-il manger".
            read, respelt = self.respell(q)
            if respelt and (res.lang == "en" or all(self.known_word(w) for w in re.findall(r"[A-Za-z]{3,}", read))):
                q, res.respelt, res.lang = read, respelt, self.language(read)
        # When al-Bukhari died, or what "sahih" means, is not something a narration can tell.
        outside = bool(_COMPILER.search(en_fold(q)) and _HIS_LIFE.search(en_fold(q)) or _TERM.match(en_fold(q)))
        if res.lang == "en" and not outside and (m := _IN_COLLECTION.match(q)):
            named = re.sub(r"\s+", " ", re.sub(r"[^a-z]+", " ", en_fold(m["a"] or m["b"]))).strip()
            if cid := next((c for c, names in ALIASES.items() if re.fullmatch(names, named)), None):
                res.only, q = cid, (m["about"] or m["topic"]).strip(" ?.!")
        res.read_as = q
        ids, x, extra = self.features(q, res.lang if tongue else "", urdu_text)
        if not ids:
            return res
        long = len(q.split()) >= LONG
        p = weigh(MODEL, x, extra["lang"], len(q.split()))
        found = {i: float(p[k]) for k, i in enumerate(ids) if p[k] >= SHOW}
        # Quoted words, and well-known sayings, go straight to the narration they come from.
        marks, plain = known.narrations_known_as(q, res.lang == "ar") if res.lang != "other" else ([], set())
        named = [self.by_slug[s] for s in marks if s in self.by_slug]
        direct = [*named, *(j for j in self.quoted(q, res.lang) if j not in named)]
        for k, i in enumerate(direct):
            found[i] = max(found.get(i, 0.0), DIRECT - 0.002 * min(k, 20))
        topic, clear = self.topic(q, res.lang), set()
        # A question much like one that people often ask is answered by the same narrations.
        kind = "en" if res.lang == "en" else "other"
        like = [(float(np.interp(close, *ASKED[kind])), *rest) for close, *rest in self.asked.nearest(kind, extra["ask"])] if not outside else []
        like = [(v, slugs, listed) for v, slugs, listed in like if v > 0 and (kind == "other" or self.shares_a_word(q, listed, slugs))]
        if res.translated and not outside:  # a common question is also known by the words that were typed, whatever the program made of them
            near = self.asked.nearest("other", self.multi.queries([res.query])[0])
            like = sorted([*like, *((v, *rest) for close, *rest in near if (v := float(np.interp(close, *ASKED["other"]))) > 0)], key=lambda x: -x[0])
        if topic and len(q.split()) >= 3 and like and like[0][0] >= CLEAR:
            topic = []  # "is adoption allowed" names one topic, but asks something about it
        for v, slugs, listed in like if not topic else ():
            for k, i in enumerate(self.by_slug[s] for s in slugs if s in self.by_slug):
                found[i] = max(found.get(i, 0.0), v - 0.01 * k)
                if v >= CLEAR:
                    clear.add(i)
            if v >= CLEAR:  # words it shares with the listed question are understood
                plain = plain | set(en_index_text(listed).split()) | (set(ar_norm(ar_bare(q)).split()) if v >= 0.91 and res.lang == "ar" else set())
        if topic:
            filed = self.filed(topic, res.lang)
            for k, i in enumerate(filed):  # after the closest matches, never instead of them
                found[i] = max(found.get(i, 0.0), SHOW + 0.1 * (1 - k / len(filed)))
            res.books = self.books_on(topic, res.lang)
        shown = sorted(((v, i) for i, v in found.items()), reverse=True)
        for members in fold(shown, lambda i: int(self.group[i]), lambda i: self.tell.get(i, frozenset()), lambda i: bool(self.has_en[i]), lambda i: bool(self.note[i]), lambda i: self.who.get(i, frozenset())):
            # speak through the best attested version that is about as relevant as the best match
            full = [m for m in members if not self.note[m[1]]] or members
            top = max(m[0] for m in full)
            near = [m for m in full if topic or m[0] >= top - 0.2]
            pr, rep = min(near, key=lambda m: (int(self.tier[m[1]]), not self.has_en[m[1]], 0 if topic else -round(m[0], 1), self.coll_rank[self.coll[m[1]]], m[1]))
            res.items.append({"id": rep, "p": top, "tier": int(self.tier[rep]), "also": [i for _, i in members if i != rep], "part": extra["where"].get(rep, 0), "direct": any(i in direct for _, i in members), "clear": any(i in clear for _, i in members)})
        res.topic = bool(topic)
        worth = self.standing(topic, res.lang) if topic else None
        for t in res.items:  # for one word, how central a narration is says more than how close it reads
            t["rank"] = 0.5 * t["p"] + worth([t["id"], *t["also"]]) if worth else t["p"]
        res.items.sort(key=lambda t: -t["rank"])
        res.absent, share = self.absent(q, res.lang, plain)
        if long and share < 1 / 3:
            res.absent = []  # a story mentions things in passing ("last weekend") that are not what it asks
        res.sure = SURE_UR if urdu_text else SURE_OTHER if res.lang != "en" else SURE_LONG if long else SURE
        sure = max(SURE_ABSENT if res.absent else 0.0, res.sure)
        res.confident = share < 1 / 3 and any(t["p"] >= sure for t in res.items) or bool(topic) and len(filed) >= 5
        res.confident = res.confident and not outside
        res.library = self._library(q, extra, 40)
        if self.fatwas and not outside and not res.only:
            res.fatwas = self.fatwas.find(q, extra["ask"], extra["ask_m"], res.lang, self.closeness, urdu=lang == "ur" if tongue else None)
        return res

    def _library(self, q: str, extra: dict, k: int) -> list[dict]:
        """Narrations found only in the wider Arabic library."""
        c, out, seen, groups = store.db(), [], set(), set()
        near = np.where(self.core_groups, -1, extra["g"])
        for j in np.argsort(-near)[:k]:
            if near[j] < LIB_SHOW:
                break
            gid = int(self.mean_ids[j])
            if c.execute("SELECT 1 FROM hadith WHERE group_id=? LIMIT 1", (gid,)).fetchone():
                continue
            r = c.execute(
                """SELECT h.id, EXISTS(SELECT 1 FROM verdicts v WHERE v.kg_id=h.id AND v.cls IS NOT NULL) graded, b.author_death_year d
                   FROM kg.hadiths h JOIN kg.books b ON b.id=h.book_id WHERE h.group_id=? ORDER BY graded DESC, (d IS NULL), d, h.id LIMIT 1""", (gid,)
            ).fetchone()
            if r:
                seen.add(r["id"])
                groups.add(gid)
                out.append({"kg": r["id"], "p": float(near[j])})
        if extra["lang"] == "ar" and (terms := ar_query_terms(q)):
            for op in (" AND ", " OR "):
                if len(out) >= k:
                    break
                for r in c.execute("SELECT rowid FROM lib.lib_fts WHERE lib_fts MATCH ? ORDER BY rank LIMIT ?", (op.join(f'"{t}"' for t in terms), k)):
                    g = c.execute("SELECT group_id FROM kg.hadiths WHERE id=?", (r[0],)).fetchone()[0]
                    if r[0] not in seen and g not in groups and not c.execute("SELECT 1 FROM hadith WHERE kg_id=? OR group_id=? LIMIT 1", (r[0], g)).fetchone():
                        seen.add(r[0])
                        if g is not None:
                            groups.add(g)
                        out.append({"kg": r[0], "p": 0.0})
        return out[:k]
