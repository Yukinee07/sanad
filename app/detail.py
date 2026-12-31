"""Everything shown when one narration is opened."""

from __future__ import annotations

import json
import re
from difflib import SequenceMatcher
from functools import lru_cache
from itertools import takewhile

from app import store
from app.same import likeness, same
from app.text import ar_norm, attribution, teller
from app.verdicts import ACCEPTED, WEAK, combine

# --- Arabic text with its narrators marked ---------------------------------

_WORD = re.compile("[\u0621-\u0652\u0670-\u06d3\ufdfa]+")


def _words(s: str):
    out = []
    for m in _WORD.finditer(s):
        w = ar_norm(m.group())
        if w:
            out.append((w[1:] if len(w) > 3 and w[0] == "و" else w, m.start(), m.end()))
    return out


def _and_prefix(first: str, rid: int) -> bool:
    """Is a leading waw the word "and", or part of the name, as in Waki'?"""
    if len(first) <= 3 or first[0] != "و":
        return False
    r = store.db().execute("SELECT ar, full_ar FROM lib.rawi WHERE id=?", (rid,)).fetchone()
    return r is None or first not in ar_norm(f"{r['ar']} {r['full_ar']}").split()


def annotate(text: str, lib_text: str, mentions, matn_start) -> tuple[list[dict], int | None]:
    """Carry narrator links from the library's copy of a text onto the copy we
    display, and find where the opening chain ends. Only spans whose every word
    agrees in both copies are linked."""
    a, b = _words(lib_text), _words(text)
    to_b: dict[int, int] = {}
    for blk in SequenceMatcher(None, [w for w, *_ in a], [w for w, *_ in b], autojunk=False).get_matching_blocks():
        for k in range(blk.size):
            to_b[blk.a + k] = blk.b + k
    spans, used = [], 0
    for rid, s, e in mentions:
        idx = [i for i, (_, x, y) in enumerate(a) if x < e and y > s]
        js = [to_b.get(i) for i in idx]
        if idx and None not in js and js == list(range(js[0], js[0] + len(js))):
            p, q = b[js[0]][1], b[js[-1]][2]
            if p >= used:
                spans.append((p, q, rid))
                used = q
    # The opening chain: names that follow one another with only "narrated to us",
    # "from" and the like in between. The first long stretch of other words ends it.
    limit = None
    if matn_start is not None:
        limit = next((b[to_b[i]][1] for i, (_, x, _y) in enumerate(a) if x >= matn_start and i in to_b), None)
    start, last = None, 0
    for p, q, _ in spans:
        if (limit is not None and p >= limit) or len(ar_norm(text[last:p]).split()) > 9:
            break
        start = last = q
    segs, at = [], 0
    for p, q, rid in spans:
        if _and_prefix(ar_norm(text[p:q]).split()[0], rid):  # keep "and" outside the link
            p = p + 1 + (1 if text[p + 1 : p + 2] in "\u064e\u064f\u0650\u0652" and text[p + 1 : p + 2] else 0)
        if p > at:
            segs.append({"t": text[at:p]})
        segs.append({"t": text[p:q], "r": rid})
        at = q
    segs.append({"t": text[at:]})
    return segs, start


def _split_at(segs: list[dict], pos: int | None) -> tuple[list[dict], list[dict]]:
    """(the opening chain, everything after it)"""
    if not pos:
        return [], segs
    left, right, at = [], [], 0
    for s in segs:
        n = len(s["t"])
        if at + n <= pos:
            left.append(s)
        elif at >= pos:
            right.append(s)
        elif "r" in s:
            left.append(s)
        else:
            left.append({"t": s["t"][: pos - at]})
            right.append({"t": s["t"][pos - at :]})
        at += n
    return left, right


# --- the chain as a tree ----------------------------------------------------


def chain_paths(sanads: list[int], type_no: int | None) -> list[list]:
    """Each chain from its source down to the compiler. A break is its own node."""
    out = []
    for s in sanads:
        path = [f"gap{s}.{k}:{i}" if store.rawi(i)["gap"] else i for k, i in enumerate(store.chain(s))]
        if type_no in (0, 1):
            path = [-1, *path]
        out.append(path)
    return out


def tree(paths: list[list]) -> dict:
    """Merge chains that share narrators into one graph, top to bottom.

    Two people of the same age sometimes narrated from each other. Merged, that
    would be a circle, so the second one is drawn again further down.
    """
    nodes: dict = {}
    edges: dict = {}
    down: dict = {}

    def leads_to(a, b) -> bool:
        todo, seen = [a], {a}
        while todo:
            x = todo.pop()
            if x == b:
                return True
            for y in down.get(x, ()):
                if y not in seen:
                    seen.add(y)
                    todo.append(y)
        return False

    for p in paths:
        last = None
        for who in p:
            key = who
            if last is not None and key not in down.get(last, ()):
                again = 1
                while key in nodes and leads_to(key, last):
                    again += 1
                    key = f"again{again}:{who}"
            if key not in nodes:
                rid = int(str(key).rsplit(":", 1)[-1])
                nodes[key] = {**store.rawi(rid), "id": key, "rawi": rid}
            if last is not None:
                down.setdefault(last, set()).add(key)
                edges[(last, key)] = edges.get((last, key), 0) + 1
            last = key
    # depth = longest way down from a source, so everyone sits below their teachers
    waiting = {i: 0 for i in nodes}
    for _, b in edges:
        waiting[b] += 1
    depth = {i: 0 for i in nodes}
    ready = [i for i, n in waiting.items() if n == 0]
    while ready:
        a = ready.pop()
        for b in down.get(a, ()):
            depth[b] = max(depth[b], depth[a] + 1)
            waiting[b] -= 1
            if waiting[b] == 0:
                ready.append(b)
    for i, n in nodes.items():
        n["depth"] = depth[i]
    return {"nodes": list(nodes.values()), "edges": [{"from": a, "to": b, "n": n} for (a, b), n in edges.items()], "chains": len(paths)}


# --- one narration ----------------------------------------------------------

BASIS = {
    "consensus": "It is in {coll}, whose narrations scholars have accepted as authentic since it was compiled.",
    "scholars": "From the published gradings listed below.",
    "compiler": "No modern grading in our sources. This is al-Tirmidhi's own remark, quoted from the text.",
    "source": "This anthology quotes it from {source}, so it carries that narration's grading.",
    "attributed": "The author of this anthology took it from al-Bukhari or Muslim, whose narrations scholars have accepted as authentic.",
    "muslim_intro": "From Muslim's introduction, which is separate from his Sahih. Not graded in our sources.",
    "muallaq": "Al-Bukhari quotes this without his full chain to it (mu'allaq), so the agreement about his Sahih does not cover it by itself.",
    "none": "None of our sources records a scholar's grading for it, so we cannot say how sound it is.",
}
# Said of an entry that has a scholar's note, but one that does not say how sound it is.
NOTE_ONLY = "The scholar's note below does not say how sound it is, so we cannot say either."


NOTES = {
    "chain": "This entry only records another chain, or points back to a narration given earlier in the book. Read the two together.",
    "names_differ": "The English names a different narrator from the Arabic. The Arabic is the original, and the chain below follows it.",
    "translator_adds": "The English adds something the Arabic does not say. Go by the Arabic here.",
    "english_elsewhere": "The English shown here does not belong to this Arabic text. The published source has the two out of step at this point, so rely on the Arabic.",
}


def grade_block(r) -> dict:
    key, name, gloss = store.TIERS[r["tier"]]
    src = store.db().execute("SELECT label FROM hadith WHERE id=?", (r["source_id"],)).fetchone() if r["source_id"] else None
    why = BASIS[r["basis"]].format(coll=store.collections()[r["coll"]]["name_en"], source=src[0] if src else "")
    if r["basis"] == "scholars" and "muallaq" in (r["flags"] or ""):
        why = BASIS["muallaq"] + " The grading comes from a scholar who judged this narration where an anthology quotes it, listed below."
        gloss = "In the judgement of the scholar named below"
    if r["basis"] == "none" and store.db().execute("SELECT 1 FROM grades WHERE hadith_id=? AND kind='scholar' LIMIT 1", (graded_as(r),)).fetchone():
        why = NOTE_ONLY
    if r["basis"] in ("scholars", "source") and r["tier"] == 3:
        cls = {g[0] for g in store.db().execute("SELECT cls FROM grades WHERE hadith_id=? AND kind='scholar' AND cls IS NOT NULL", (graded_as(r),))}
        ok, weak = cls & ACCEPTED, cls & WEAK
        why += (
            " Some accept it and some consider it weak." if ok and weak else " It is accepted except for part of it. The scholar's own words say which part." if not ok and not weak
            else " Some accept all of it, and some all but a part." if ok else " Some consider it weak, and some accept part of it."
        )
        sides: dict[str, set[bool]] = {}
        for g in store.db().execute("SELECT grader, cls FROM grades WHERE hadith_id=? AND kind='scholar' AND cls IS NOT NULL", (graded_as(r),)):
            sides.setdefault(g["grader"], set()).add(g["cls"] in ACCEPTED)
        if sides.get("Zubair Ali Zai", set()) ^ sides.get("Darussalam edition", set()) == {True, False}:
            why += " The gradings of Zubair Ali Zai and of the Darussalam edition, which prints his work, are not the same here."
    elif r["basis"] == "scholars" and not r["agree"]:
        why += " They do not all agree on the degree."
    elif r["basis"] == "source" and r["tier"] == 1 and not r["agree"]:
        why += " An editor of this anthology disputes it: see his words below."
    return {"tier": r["tier"], "key": key, "name": name, "gloss": gloss, "why": why, "agree": bool(r["agree"])}


def said_by(tier: int, grades: list[dict]) -> list[dict]:
    """Who stands behind the group a narration is listed under, and who does not.
    Nobody is named for a ruling they did not give."""
    says = {"sahih": "sahih", "hasan_sahih": "sahih", "hasan": "hasan", "partial": "part", "daif": "weak", "daif_jiddan": "rejected", "mawdu": "rejected"}
    out: dict[str, list[str]] = {}
    for g in grades:
        how = says.get(g["cls"] or "")
        if how and g["kind"] == "scholar" and g["by"] not in out.setdefault(how, []):
            out[how].append(g["by"])
    own = {1: "sahih", 2: "hasan", 4: "weak", 5: "rejected"}.get(tier)
    order = sorted(("sahih", "hasan", "part", "weak", "rejected"), key=lambda k: k != own)
    return [{"how": k, "by": out[k]} for k in order if out.get(k)]


def graded_as(r) -> int:
    """Whose gradings apply: the entry's own, or its source's when it has none."""
    own = store.db().execute("SELECT 1 FROM grades WHERE hadith_id=? LIMIT 1", (r["id"],)).fetchone()
    return r["id"] if own or not r["source_id"] else r["source_id"]


def in_urdu(i: int, source: int | None) -> dict | None:
    """The Urdu translation of an entry, or, for an anthology, of the narration it quotes."""
    if not (store.BUILD / "urdu.db").exists():
        return None
    r = store.db().execute("SELECT u.text, h.label, h.id FROM ux.urdu u JOIN hadith h ON h.id=u.hadith_id WHERE u.hadith_id IN (?, ?) ORDER BY u.hadith_id<>? LIMIT 1", (i, source or i, i)).fetchone()
    return {"text": r["text"], "of": r["label"] if r["id"] != i else None} if r else None


def card(i: int) -> dict:
    """The short form used in lists."""
    c = store.db()
    r = c.execute("SELECT * FROM hadith WHERE id=?", (i,)).fetchone()
    coll = store.collections()[r["coll"]]
    book = store.book_names().get((r["coll"], r["book_no"]), ("", ""))
    who = store.companions_of(i if not r["source_id"] else r["source_id"])
    grades = [{"by": g["grader"], "label": g["label"] or g["label_ar"], "cls": g["cls"], "kind": g["kind"]} for g in
              c.execute("SELECT * FROM grades WHERE hadith_id=? ORDER BY rowid", (graded_as(r),))]
    return {
        "slug": r["slug"], "label": r["label"], "coll": r["coll"], "coll_name": coll["name_en"], "book": book[0], "chapter": r["chapter_en"],
        "narrator": r["narrator"], "en": r["text_en"], "ar": r["text_ar"], "ur": in_urdu(i, r["source_id"]), "tier": r["tier"], "grade": store.TIERS[r["tier"]][1],
        "basis": r["basis"], "agree": bool(r["agree"]), "type": store.TYPES[r["type_no"]][0] if r["type_no"] is not None else None,
        "from": [{"id": p["id"], "name": p["name"], "ar": p["ar"]} for p in who[:3]],
        "from_text": None if who else teller(r["narrator"], r["text_en"]),  # named in the English, not matched to a person
        "graders": grades, "said_by": said_by(r["tier"], grades) if r["basis"] != "consensus" else [],
        "why": grade_block(r)["why"] if r["tier"] == 6 else None,  # an ungraded narration says so, and why, wherever it is shown
        "notes": [NOTES[f] for f in (r["flags"] or "").split(",") if f in NOTES],
    }


@lru_cache(maxsize=400)
def _group_words(group: int) -> list[tuple[int, frozenset[str], frozenset[str]]]:
    return [(r[0], frozenset(r[1].split()), frozenset(r[2].split())) for r in store.db().execute("SELECT kg_id, words, tellers FROM lib.telling WHERE group_id=?", (group,))]


def alike(kg_id: int | None) -> set[int]:
    """Library records that report the same narration as this one, itself included."""
    if kg_id is None:
        return set()
    me = store.db().execute("SELECT group_id, words, tellers FROM lib.telling WHERE kg_id=?", (kg_id,)).fetchone()
    if me is None:
        return {kg_id}
    mine, who = frozenset(me["words"].split()), frozenset(me["tellers"].split())
    return {kg_id} | {k for k, words, tellers in _group_words(me["group_id"]) if same(mine, words, bool(who & tellers))}


def told_before(r) -> dict | None:
    """The narration that an entry with only another chain belongs to: the nearest one before it that tells it."""
    if "chain" not in (r["flags"] or "").split(","):
        return None
    q = "SELECT slug, label, group_id FROM hadith WHERE coll=? AND id<? AND id>?-40 AND book_no IS ? AND coalesce(flags, '') NOT LIKE '%chain%' ORDER BY id DESC"
    near = store.db().execute(q, (r["coll"], r["id"], r["id"], r["book_no"])).fetchall()
    best = next((x for x in near if r["group_id"] is not None and x["group_id"] == r["group_id"]), near[0] if near else None)
    return {"slug": best["slug"], "label": best["label"]} if best else None


def translation_of(r) -> dict | None:
    """For an entry with no English: the translation of the same narration in another
    collection, told by the same Companion in very nearly the same words."""
    if r["text_en"] or r["kg_id"] is None or r["group_id"] is None:
        return None
    c = store.db()
    me = c.execute("SELECT words, tellers FROM lib.telling WHERE kg_id=?", (r["kg_id"],)).fetchone()
    if me is None:
        return None
    mine, who = frozenset(me["words"].split()), frozenset(me["tellers"].split())
    near = {k: likeness(mine, words) for k, words, tellers in _group_words(r["group_id"]) if who & tellers and len(mine & words) >= 3}
    best = None
    for x in c.execute(
        "SELECT h.slug, h.label, h.narrator, h.text_en, h.kg_id, h.tier FROM hadith h JOIN collections k ON k.id=h.coll "
        "WHERE h.group_id=? AND h.text_en<>'' AND h.source_id IS NULL AND coalesce(h.flags, '')='' ORDER BY k.sort, h.id", (r["group_id"],)
    ):
        s = near.get(x["kg_id"], 0.0)
        if s >= 0.8 and (best is None or s > best[0] + 0.02):
            best = (s, x)
    return {k: best[1][k] for k in ("slug", "label", "narrator")} | {"en": best[1]["text_en"]} if best else None


def parallels(r) -> dict:
    """Where else this narration is found, and what else is told on the subject."""
    if r["group_id"] is None:
        return {"collections": [], "related": [], "library": 0, "books": []}
    c = store.db()
    mine = r["source_id"] or r["id"]
    twins = alike(r["kg_id"])
    near, related = [], []
    for x in c.execute(
        "SELECT h.* FROM hadith h JOIN collections k ON k.id=h.coll WHERE h.group_id=? AND h.id NOT IN (?,?) AND h.source_id IS NULL ORDER BY k.sort, h.id",
        (r["group_id"], r["id"], mine),
    ):
        (near if x["kg_id"] in twins else related).append({"slug": x["slug"], "label": x["label"], "tier": x["tier"], "grade": store.TIERS[x["tier"]][1]})
    marks = ",".join("?" * len(twins))
    books = [
        {"id": x["book_id"], "name": store.library_books()[x["book_id"]]["name"], "author": store.library_books()[x["book_id"]]["author_name"],
         "died": store.library_books()[x["book_id"]]["author_death_year"], "n": x["n"], "first": x["f"]}
        for x in c.execute(f"SELECT book_id, count(*) n, min(id) f FROM kg.hadiths WHERE id IN ({marks}) GROUP BY 1 ORDER BY n DESC", tuple(twins))
    ]
    return {"collections": near, "related": related, "library": sum(b["n"] for b in books), "books": books}


def explanations(hid: int) -> list[dict]:
    out = []
    for x in store.db().execute(
        "SELECT e.*, l.score FROM sx.explain_link l JOIN sx.explain e ON e.id=l.explain_id WHERE l.hadith_id=? ORDER BY (e.explanation_en IS NULL), l.score DESC LIMIT 2", (hid,)
    ):
        lang = "en" if x["explanation_en"] else "ar"
        out.append({
            "id": x["id"], "lang": lang, "title": x["title_en"] or x["title_ar"], "text": x["explanation_en"] or x["explanation_ar"],
            "benefits_ar": json.loads(x["benefits_ar"]) if x["benefits_ar"] else [], "url": f"https://hadeethenc.com/{lang}/browse/hadith/{x['id']}",
        })
    return out[:1] if out and out[0]["lang"] == "en" else out


@lru_cache(maxsize=512)
def hadith(slug: str) -> dict | None:
    c = store.db()
    r = c.execute("SELECT * FROM hadith WHERE slug=?", (slug,)).fetchone()
    if r is None:
        return None
    src = c.execute("SELECT * FROM hadith WHERE id=?", (r["source_id"],)).fetchone() if r["source_id"] else None
    base = src or r
    coll = store.collections()[r["coll"]]
    book = store.book_names().get((r["coll"], r["book_no"]), ("", ""))

    segs, isnad = [{"t": r["text_ar"]}], []
    if r["kg_id"] is not None and src is None:
        k = c.execute("SELECT nass, matn_start FROM kg.hadiths WHERE id=?", (r["kg_id"],)).fetchone()
        ment = [(store.NAMESAKES.get((r["kg_id"], i), i), a, b) for i, a, b in
                c.execute("SELECT rawi_id, start, end FROM kg.hadith_rawis WHERE hadith_id=? AND rawi_id IS NOT NULL ORDER BY start", (r["kg_id"],))]
        segs, start = annotate(r["text_ar"], k["nass"], ment, k["matn_start"])
        isnad, segs = _split_at(segs, start)

    sanads = [x[0] for x in c.execute("SELECT sanad_id FROM chains WHERE hadith_id=? ORDER BY place, sanad_id", (base["id"],))]
    shared = c.execute("SELECT max(shared) FROM chains WHERE hadith_id=?", (base["id"],)).fetchone()[0]
    paths, how = chain_paths(sanads, base["type_no"]), "recorded"
    if not paths and (p := store.path_from_text(base["id"])):
        paths, how = [p], "read from the text"
    grades = [
        {"by": g["grader"], "label": g["label"], "ar": g["label_ar"], "cls": g["cls"], "kind": g["kind"], "edition": g["edition"]}
        for g in c.execute("SELECT * FROM grades WHERE hadith_id=? ORDER BY kind DESC, rowid", (graded_as(r),))
    ]
    prev = c.execute("SELECT slug, label FROM hadith WHERE coll=? AND id<? ORDER BY id DESC LIMIT 1", (r["coll"], r["id"])).fetchone()
    nxt = c.execute("SELECT slug, label FROM hadith WHERE coll=? AND id>? ORDER BY id LIMIT 1", (r["coll"], r["id"])).fetchone()
    quoted = [dict(x) for x in c.execute("SELECT slug, label FROM hadith WHERE source_id=? ORDER BY id", (r["id"],))]
    return {
        **card(r["id"]),
        "coll_name_ar": coll["name_ar"], "author": coll["author_en"], "died": coll["died_ah"], "book_ar": book[1], "book_no": r["book_no"], "chapter_ar": r["chapter_ar"],
        "isnad": isnad, "matn": segs, "verdict": grade_block(r), "grades": grades,
        "type_name": store.TYPES[r["type_no"]][1:] if r["type_no"] is not None else None,
        "tree": tree(paths) if paths else None, "tree_how": how if paths else None, "tree_shared": bool(shared),
        "source": {"slug": src["slug"], "label": src["label"]} if src else None, "quoted_in": quoted,
        "parallels": parallels(r), "record": base["kg_id"], "explanations": explanations(base["id"]),
        "note_en": r["note_en"], "elsewhere": translation_of(r), "points_to": told_before(r),
        "url": r["url"], "prev": dict(prev) if prev else None, "next": dict(nxt) if nxt else None,
    }


_COMPILER_AR = {"tirmidhi": ("ابو", "عيسي"), "shamail": ("ابو", "عيسي"), "abudawud": ("ابو", "داود"), "nasai": ("ابو", "عبد")}


@lru_cache(maxsize=512)
def told_ar(slug: str) -> str:
    """The narration in Arabic without its chain, and without the compiler's remark after it."""
    h = hadith(slug)
    text = "".join(s["t"] for s in h["matn"]).strip(" ،.:-ـ\n")
    words = re.split(r"(\s+)", text)
    plain = [ar_norm(w).strip() for w in words[::2]]
    if plain[:2] == ["رضي", "الله"]:  # belongs to the narrator's name before it
        k = next((i for i, w in enumerate(plain[:7]) if w.startswith("عن")), -1) + 1
        k += sum(1 for _ in takewhile(lambda w: not w, plain[k:]))
        words, plain = words[2 * k :], plain[k:]
        text = "".join(words)
    remark = {_COMPILER_AR.get(h["coll"]), ("وفي", "الباب"), ("في", "الباب")}  # "Abu 'Isa said ...", "on this topic there is also ..."
    end = next((i for i in range(6, len(plain) - 2) if plain[i] in ("قال", "وقال") and tuple(plain[i + 1 : i + 3]) in remark), None)
    return "".join(words[: 2 * end - 1]).strip() if end else text


# --- all routes of one narration ---------------------------------------------

SIX, NINE = (1, 2, 3, 4, 5, 6), (1, 2, 3, 4, 5, 6, 7, 8, 9)


@lru_cache(maxsize=128)
def routes(record: int, scope: str = "six", companion: int | None = None, limit: int = 300) -> dict:
    """Every recorded chain of the same narration, merged: where routes meet and part."""
    c = store.db()
    books = {"six": SIX, "nine": NINE}.get(scope)
    twins = alike(record)
    q = f"SELECT s.id, h.id hid, h.type_no, h.nass FROM kg.hadiths h JOIN kg.sanads s ON s.hadith_id=h.id WHERE h.id IN ({','.join('?' * len(twins))})"
    args: list = list(twins)
    if books:
        q += f" AND h.book_id IN ({','.join('?' * len(books))})"
        args += books
    whose: dict[int, int | None] = {}
    uniq: dict[tuple, list] = {}  # the same chain in two chapters of a book is one route
    for r in c.execute(q + " ORDER BY h.book_id, h.id, s.id", args).fetchall():
        if r["hid"] not in whose:
            whose[r["hid"]] = attribution(r["type_no"], r["nass"])
        p = chain_paths([r["id"]], whose[r["hid"]])[0]
        uniq.setdefault(tuple(x if not isinstance(x, str) else "gap" for x in p), p)
    people: dict[int, int] = {}
    paths = []
    for p in uniq.values():
        top = next((x for x in p if x != -1 and not isinstance(x, str)), None)
        if top is not None and store.rawi(top)["band"] != "companion" and p[0] == -1:
            top = None  # the Companion is missing in this chain
        if top is not None:
            people[top] = people.get(top, 0) + 1
        if companion is None or top == companion:
            paths.append(p)
    t = tree(paths[:limit]) if paths else {"nodes": [], "edges": [], "chains": 0}
    # the pivot: the narrator closest to the Prophet through whom the routes then fan out
    out: dict = {}
    for e in t["edges"]:
        out.setdefault(e["from"], set()).add(e["to"])
    pivots = sorted((n for n in t["nodes"] if n["rawi"] != -1 and not n["gap"] and len(out.get(n["id"], ())) >= 3), key=lambda n: -len(out[n["id"]]))
    return {
        **t, "total": len(paths), "all": len(uniq), "shown": min(len(paths), limit), "pivot": pivots[0]["id"] if pivots else None,
        "companions": [{**store.rawi(i), "routes": n} for i, n in sorted(people.items(), key=lambda x: -x[1])[:40]],
    }


# --- library records ---------------------------------------------------------


def library_grade(kg_id: int) -> tuple[int, list[dict], bool]:
    vs = [dict(v) for v in store.db().execute("SELECT * FROM verdicts WHERE kg_id=?", (kg_id,))]
    classes = [v["cls"] for v in vs if v["cls"]]  # also two by one scholar, who may have judged two chains
    if not classes:
        return 6, vs, True
    tier, _, one = combine(classes)
    return tier, vs, one


def library_card(kg_id: int) -> dict | None:
    c = store.db()
    h = c.execute("SELECT * FROM kg.hadiths WHERE id=?", (kg_id,)).fetchone()
    if h is None:
        return None
    b = store.library_books()[h["book_id"]]
    tier, vs, one = library_grade(kg_id)
    a, z = h["matn_start"], h["matn_end"]
    kind = attribution(h["type_no"], h["nass"])
    core = c.execute("SELECT id, slug, label, tier, agree FROM hadith WHERE kg_id=? AND source_id IS NULL ORDER BY id LIMIT 1", (kg_id,)).fetchone()
    if core:  # the same entry as in the collections, so the same grading
        tier, one = core["tier"], bool(core["agree"])
        vs = [{**g, "label_ar": g["label_ar"] or g["label"]} for g in map(dict, c.execute("SELECT * FROM grades WHERE hadith_id=? ORDER BY kind DESC, rowid", (core["id"],)))]
    elif h["book_id"] in (1, 2) and not c.execute(  # a report of the two Sahihs that has no entry of its own there
        "SELECT 1 FROM kg.sanads s JOIN kg.sanad_rawis x ON x.sanad_id=s.id JOIN lib.rawi r ON r.id=x.rawi_id WHERE s.hadith_id=? AND r.gap='taliq' LIMIT 1", (kg_id,)
    ).fetchone():
        tier = 1
    return {
        "id": kg_id, "book": b["name"], "author": b["author_name"], "died": b["author_death_year"], "no": h["no_inbook"],
        "ar": h["nass"][a:z] if a is not None and z and z - a > 15 else h["nass"], "tier": tier, "grade": store.TIERS[tier][1], "agree": one,
        "type": store.TYPES[kind][0] if kind is not None else None, "graders": [{"by": v["grader"], "ar": v["label_ar"], "cls": v["cls"], "edition": v["edition"]} for v in vs],
        "core": {"slug": core["slug"], "label": core["label"]} if core else None, "group": h["group_id"],
    }


@lru_cache(maxsize=256)
def library_hadith(kg_id: int) -> dict | None:
    base = library_card(kg_id)
    if base is None:
        return None
    c = store.db()
    h = c.execute("SELECT * FROM kg.hadiths WHERE id=?", (kg_id,)).fetchone()
    ment = c.execute("SELECT rawi_id, start, end FROM kg.hadith_rawis WHERE hadith_id=? AND rawi_id IS NOT NULL ORDER BY start", (kg_id,)).fetchall()
    segs, start = annotate(h["nass"], h["nass"], ment, h["matn_start"])
    isnad, matn = _split_at(segs, start)
    kind = attribution(h["type_no"], h["nass"])
    paths, how = chain_paths([r[0] for r in c.execute("SELECT id FROM kg.sanads WHERE hadith_id=? ORDER BY id", (kg_id,))], kind), "recorded"
    if not paths and (p := store.inferred_path(kg_id)):
        paths, how = [p], "read from the text"
    twins = alike(kg_id)
    translated = []
    if h["group_id"] is not None:
        translated = [{"slug": x["slug"], "label": x["label"], "tier": x["tier"], "grade": store.TIERS[x["tier"]][1], "en": x["text_en"]}
                      for x in c.execute("SELECT * FROM hadith WHERE group_id=? AND source_id IS NULL AND text_en<>'' ORDER BY tier, id", (h["group_id"],)) if x["kg_id"] in twins][:12]
    key, name, gloss = store.TIERS[base["tier"]]
    return {**base, "isnad": isnad, "matn": matn, "tree": tree(paths) if paths else None, "tree_how": how if paths else None, "same": translated,
            "verdict": {"tier": base["tier"], "key": key, "name": name, "gloss": gloss, "agree": base["agree"]}, "type_name": store.TYPES[kind][1:] if kind is not None else None}


# --- narrators ---------------------------------------------------------------


@lru_cache(maxsize=512)
def narrator(i: int) -> dict | None:
    c = store.db()
    r = c.execute("SELECT * FROM lib.rawi WHERE id=? AND gap IS NULL", (i,)).fetchone()
    if r is None:
        return None
    people = lambda q: [{**store.rawi(x[0]), "shared": x[1]} for x in c.execute(q, (i,)) if not store.rawi(x[0])["gap"]]  # noqa: E731
    said = [
        {"critic": a["shuhra"], "died": a["death_year"] or None, "ar": a["qawl"]}
        for a in c.execute("SELECT a.shuhra, a.death_year, q.qawl FROM kg.aqwal q JOIN kg.alems a ON a.id=q.alem_id WHERE q.rawi_id=? ORDER BY a.death_year LIMIT 60", (i,))
    ]
    told = [r2["slug"] for r2 in c.execute(
        """SELECT DISTINCT h.slug FROM kg.sanad_rawis x JOIN chains k ON k.sanad_id=x.sanad_id JOIN hadith h ON h.id=k.hadith_id
           WHERE x.rawi_id=? AND h.text_en<>'' ORDER BY h.tier, h.id LIMIT 12""", (i,))]
    return {
        **store.rawi(i), "alt": r["alt"], "full_ar": r["full_ar"], "birth": r["birth"], "lived": r["lived"], "died_in": r["died_in"], "ikhtilat": bool(r["ikhtilat"]),
        "teachers": people("SELECT teacher, n FROM lib.edge WHERE student=? ORDER BY n DESC LIMIT 24"),
        "students": people("SELECT student, n FROM lib.edge WHERE teacher=? ORDER BY n DESC LIMIT 24"),
        "n_teachers": c.execute("SELECT count(*) FROM lib.edge e JOIN lib.rawi x ON x.id=e.teacher WHERE e.student=? AND x.gap IS NULL", (i,)).fetchone()[0],
        "n_students": c.execute("SELECT count(*) FROM lib.edge e JOIN lib.rawi x ON x.id=e.student WHERE e.teacher=? AND x.gap IS NULL", (i,)).fetchone()[0],
        "said": said, "examples": [card(c.execute("SELECT id FROM hadith WHERE slug=?", (s,)).fetchone()[0]) for s in told[:6]],
    }
