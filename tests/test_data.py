"""What must be true of the built data. These run against the real databases."""

import json
import re

import numpy as np
import pytest

from app import asked, detail, known, store
from app.text import ar_compare_tokens, ar_norm, en_fold, teller
from app.verdicts import ACCEPTED, WEAK, classify_ruling


def one(db, q, *a):
    return db.execute(q, a).fetchone()[0]


# --- shape ------------------------------------------------------------------


def test_nothing_went_missing(db):
    n = {r[0]: r[1] for r in db.execute("SELECT id, n FROM collections")}
    assert n["bukhari"] >= 7270 and n["muslim"] >= 7450 and n["abudawud"] >= 5270
    assert n["tirmidhi"] >= 3990 and n["nasai"] >= 5750 and n["ibnmajah"] >= 4340
    assert one(db, "SELECT count(*) FROM kg.hadiths") == 715790
    for cid, k in n.items():
        assert one(db, "SELECT count(*) FROM hadith WHERE coll=?", cid) == k


def test_every_entry_has_its_text_and_a_unique_address(db):
    assert one(db, "SELECT count(*) FROM hadith WHERE trim(text_ar)=''") <= 5
    assert one(db, "SELECT count(*) - count(DISTINCT slug) FROM hadith") == 0
    assert one(db, "SELECT count(*) FROM hadith WHERE text_en='' AND coll NOT IN ('darimi','ahmad')") <= 10


def test_the_english_is_not_cut_off_from_its_opening(db):
    r = db.execute("SELECT narrator, text_en FROM hadith WHERE slug='muslim:1598'").fetchone()
    assert "cursed" in r["text_en"] and "two witnesses" in r["text_en"]
    assert one(db, "SELECT count(*) FROM hadith WHERE length(narrator) - length(replace(narrator,' ','')) > 16") == 0


# --- authenticity -------------------------------------------------------------


def test_the_two_sahihs_are_never_called_weak(db):
    rows = db.execute("SELECT basis, tier, count(*) n FROM hadith WHERE coll IN ('bukhari','muslim') GROUP BY 1, 2").fetchall()
    assert {(r["basis"], r["tier"]) for r in rows} == {("consensus", 1), ("scholars", 1), ("muallaq", 6), ("muslim_intro", 6)}
    assert sum(r["n"] for r in rows if r["tier"] == 6) < 240


def test_tier_always_follows_from_the_gradings_shown(db):
    """No narration may sit in a group its own listed gradings do not support."""
    bad = []
    from pipeline.build_core import NOT_HIS

    for h in db.execute("SELECT id, slug, tier, type_no FROM hadith WHERE basis='scholars'"):
        sides = set()
        for g in db.execute("SELECT cls, coalesce(label_ar, label) said FROM grades WHERE hadith_id=? AND kind='scholar' AND cls IS NOT NULL", (h["id"],)):
            # "sound, as a Companion's words" does not accept it as the Prophet's
            his = not (h["type_no"] in (0, 1) and NOT_HIS.search(" " + " ".join(ar_norm(g["said"]).split()[:7]) + " "))
            sides.add("weak" if g["cls"] in WEAK else "ok" if g["cls"] in ACCEPTED and his else "part")
        should = {1: {"ok"}, 2: {"ok"}, 4: {"weak"}, 5: {"weak"}}.get(h["tier"])
        # "Scholars differ": two sides, or accepted by them only in part
        if sides != should if should else len(sides) < 2 and sides != {"part"}:
            bad.append(h["slug"])
    assert not bad, bad[:10]


def test_what_al_bukhari_left_hanging_has_a_scholars_ruling_or_none(db):
    """He quotes some narrations without his full chain. His name alone does not vouch
    for them, but the ruling of an editor who graded the same text elsewhere does."""
    rows = db.execute("SELECT id, slug, tier, basis, text_ar FROM hadith WHERE coll='bukhari' AND flags LIKE '%muallaq%'").fetchall()
    assert 120 < len(rows) < 180
    ruled = [r for r in rows if r["basis"] == "scholars"]
    assert {"bukhari:2311", "bukhari:41", "bukhari:5707"} <= {r["slug"] for r in ruled}
    for r in ruled:
        for g in db.execute("SELECT grader, cls, edition FROM grades WHERE hadith_id=?", (r["id"],)):
            num = re.search(r"no\. (\S+)$", g["edition"]).group(1)
            coll = "mishkat" if "Mishkat" in g["edition"] else "bulugh"
            entry = db.execute("SELECT source_id, text_ar FROM hadith WHERE coll=? AND num=?", (coll, num)).fetchone()
            its, quoted = set(ar_compare_tokens(r["text_ar"])), set(ar_compare_tokens(entry["text_ar"]))
            assert entry["source_id"] == r["id"] and len(its & quoted) >= 0.4 * len(its), r["slug"]
    # only its opening words are quoted and graded elsewhere, so the rest stays without a grade
    h = detail.hadith("bukhari:5590")
    assert h["verdict"]["tier"] == 6 and "without his full chain" in h["verdict"]["why"]


def test_a_class_is_what_the_scholars_own_words_say(db):
    """The group never comes from anywhere but the Arabic words shown beside it."""
    q = "SELECT h.slug, g.label_ar, g.cls FROM grades g JOIN hadith h ON h.id=g.hadith_id WHERE g.kind='scholar' AND g.label_ar IS NOT NULL"
    odd = {r["slug"] for r in db.execute(q) if classify_ruling(r["label_ar"]) != r["cls"]}
    # two rulings of one edition on one number, joined by a slash: accepted and weak, so "in part"
    assert odd <= {"nasai:4373", "nasai:5217"}, odd
    assert not [r["kg_id"] for r in db.execute("SELECT kg_id, label_ar, cls FROM verdicts") if classify_ruling(r["label_ar"]) != r["cls"]]


def test_the_english_label_never_contradicts_the_class(db):
    for r in db.execute("SELECT DISTINCT label, cls FROM grades WHERE kind='scholar' AND label_ar IS NOT NULL AND label<>''"):
        said = r["label"].lower()
        if r["cls"] in ("sahih", "hasan", "hasan_sahih"):
            assert not re.search(r"\bweak\b|da'if|fabricat|rejected|except", said.split(" by ")[0].split("(")[0]), tuple(r)
        if r["cls"] in ("daif", "daif_jiddan", "mawdu"):
            assert not re.match(r"(?:its chain is )?(?:sahih|hasan)$", said), tuple(r)


def test_ungraded_means_no_verdict_was_hidden(db):
    q = """SELECT count(*) FROM hadith h WHERE h.basis='none' AND h.source_id IS NULL
           AND EXISTS (SELECT 1 FROM grades g WHERE g.hadith_id=h.id AND g.cls IS NOT NULL)"""
    assert one(db, q) == 0


def test_only_real_graders_are_credited(db):
    names = {r[0] for r in db.execute("SELECT DISTINCT grader FROM grades")}
    assert names == {
        "Al-Albani", "Zubair Ali Zai", "Shu'ayb al-Arna'ut", "Darussalam edition", "Salim al-Hilali", "Husayn Salim Asad", "Samir al-Zuhayri", "Maher Yasin al-Fahl",
        "Al-Tirmidhi (his own remark in the text)",
    }
    lib = {r[0] for r in db.execute("SELECT DISTINCT grader FROM verdicts")}
    assert lib == {"Al-Albani", "Shu'ayb al-Arna'ut", "Al-Dhahabi", "Husayn Salim Asad", "Muhammad Mustafa al-A'zami"}


def test_al_tirmidhis_own_remark_is_really_in_his_text(db):
    for r in db.execute("SELECT g.label_ar, h.text_ar, h.slug FROM grades g JOIN hadith h ON h.id=g.hadith_id WHERE g.kind='compiler' ORDER BY h.id LIMIT 400"):
        said, text = ar_compare_tokens(r["label_ar"]), ar_compare_tokens(r["text_ar"])
        assert any(text[i : i + len(said)] == said for i in range(len(text))), r["slug"]


# Well known narrations whose gradings were read one by one when this was written.
KNOWN_GRADES = [
    ("abudawud:4607", 1),  # hold fast to my Sunnah: sahih by al-Albani and Zubair Ali Zai
    ("tirmidhi:2516", 1),  # be mindful of Allah: sahih by al-Albani and al-Arna'ut, hasan by Zubair Ali Zai, so the majority
    ("abudawud:82", 2),  # sahih by one, hasan by the other, so the lower
    ("ibnmajah:4102", 3),  # renounce the world: sahih by al-Albani, weak by al-Arna'ut and Zubair Ali Zai
]


@pytest.mark.parametrize("slug,tier", KNOWN_GRADES)
def test_known_gradings(db, slug, tier):
    r = db.execute("SELECT tier FROM hadith WHERE slug=?", (slug,)).fetchone()
    got = [tuple(g) for g in db.execute("SELECT grader, label FROM grades WHERE hadith_id=(SELECT id FROM hadith WHERE slug=?)", (slug,))]
    assert r["tier"] == tier, got


# --- chains -------------------------------------------------------------------

# Read off sunnah.com by hand on 2026-12-30: the narrators it links in each text.
ON_SUNNAH_COM = {
    "abudawud:61": [5551, 8160, 3436, 5062, 7185, 5722],
    "nasai:5647": [3719, 4716, 5223, 7270, 2069],
    "ibnmajah:4339": [5551, 2122, 7673, 902, 5448, 5079],
    "muslim:911b": [5435, 8247, 7607, 989, 6508, 5680],
    "tirmidhi:3174": [4232, 2969, 3281, 6458, 720],
}


@pytest.mark.parametrize("slug,ids", ON_SUNNAH_COM.items())
def test_chains_match_sunnah_com(db, slug, ids):
    q = """SELECT DISTINCT x.rawi_id FROM hadith h JOIN chains c ON c.hadith_id=h.id JOIN kg.sanad_rawis x ON x.sanad_id=c.sanad_id
           WHERE h.slug=? AND x.pos > 0"""
    assert {r[0] for r in db.execute(q, (slug,))} == set(ids)


def test_the_first_hadith_of_al_bukhari():
    h = detail.hadith("bukhari:1")
    names = [n["name"] for n in sorted(h["tree"]["nodes"], key=lambda n: n["depth"])]
    assert names[0].startswith("Prophet Muhammad") and names[1] == "'Umar ibn al-Khattab"
    assert names[-1] == "Muhammad ibn Isma'il al-Bukhari" and len(names) == 8
    assert "Sahih Muslim 1907a" in [p["label"] for p in h["parallels"]["collections"]]


def test_its_routes_fan_out_from_yahya_ibn_said():
    h = detail.hadith("bukhari:1")
    r = detail.routes(h["record"], "six")
    assert store.rawi(r["pivot"])["name"] == "Yahya ibn Sa'id al-Ansari"


def test_every_chain_ends_with_the_author_of_its_book(db):
    q = """SELECT h.coll, x.rawi_id, count(*) n FROM chains c JOIN hadith h ON h.id=c.hadith_id JOIN kg.sanad_rawis x ON x.sanad_id=c.sanad_id AND x.pos=0 GROUP BY 1, 2"""
    seen: dict = {}
    for r in db.execute(q):
        seen.setdefault(r["coll"], {})[r["rawi_id"]] = r["n"]
    for coll, who in seen.items():
        assert max(who.values()) / sum(who.values()) > 0.97, (coll, who)


def test_chain_narrators_are_named_in_the_entrys_own_text(db):
    """The compiler's direct teacher must appear in the Arabic we display."""
    rows = db.execute(
        """SELECT h.slug, h.text_ar, c.sanad_id, h.kg_id, x.rawi_id FROM hadith h JOIN chains c ON c.hadith_id=h.id AND c.shared=0
           JOIN kg.sanad_rawis x ON x.sanad_id=c.sanad_id AND x.pos=1 WHERE h.id % 23 = 0"""
    ).fetchall()
    ok = checked = 0
    for r in rows:
        if store.rawi(r["rawi_id"])["gap"]:
            continue
        nass = one(db, "SELECT nass FROM kg.hadiths WHERE id=?", r["kg_id"])
        spans = [nass[m[0] : m[1]] for m in db.execute("SELECT start, end FROM kg.hadith_rawis WHERE hadith_id=? AND rawi_id=?", (r["kg_id"], r["rawi_id"]))]
        if not spans:
            continue
        checked += 1
        strip = lambda w: w[1:] if len(w) > 3 and w[0] == "و" else w  # noqa: E731
        text = " " + " ".join(strip(w) for w in ar_compare_tokens(r["text_ar"])) + " "
        ok += any(" " + " ".join(strip(w) for w in ar_compare_tokens(s)) + " " in text for s in spans)
    assert checked > 1200 and ok / checked > 0.985, (ok, checked)


def test_narrator_links_cover_exactly_the_same_words(db):
    """Marking up the Arabic must not change a single character of it."""
    for r in db.execute("SELECT slug, text_ar FROM hadith WHERE kg_id IS NOT NULL AND id % 401 = 0"):
        h = detail.hadith(r["slug"])
        assert "".join(s["t"] for s in h["isnad"] + h["matn"]) == r["text_ar"], r["slug"]


def test_a_report_about_the_prophet_is_never_called_a_companions(db):
    q = "SELECT slug, text_ar FROM hadith WHERE type_no IN (2, 3) AND source_id IS NULL"
    assert [r["slug"] for r in db.execute(q) if "رسول الله" in ar_norm(r["text_ar"])] == []
    assert one(db, "SELECT type_no FROM hadith WHERE slug='bukhari:1'") == 1
    # he freed Safiyya and married her: the library files this as a Companion's report
    assert one(db, "SELECT type_no FROM hadith WHERE slug='ibnmajah:1958'") is None


COMPANIONS = {  # as the English names them, and as the chain does
    "Abu Hurayra": "Abu Huraira|Abu Hurairah|Abu Hurayrah|AbuHurayrah", "'A'isha bint Abi Bakr": "Aisha|Aishah|A'isha|`Aisha", "Abu Musa al-Ash'ari": "Abu Musa|Abu Musa Al-Ash'ari",
    "'Abd Allah ibn 'Abbas": "Ibn 'Abbas|Ibn `Abbas|Ibn Abbas|Abdullah ibn Abbas", "Abu Sa'id al-Khudri": "Abu Sa'id al-Khudri|Abu Sa`id Al-Khudri|Abu Sa'eed Al-Khudri",
    "Al-Bara' ibn 'Azib": "Al-Bara|Al-Bara' bin 'Azib", "Umm Salama": "Umm Salamah|Um Salama|Umm Salama", "Abu Dharr al-Ghifari": "Abu Dharr|Abu Dhar",
}


def test_the_companion_shown_is_the_one_the_text_names(db):
    """The English translation was made without our chains, so it is a check on them."""
    names = {n.lower(): who for who, all_ in COMPANIONS.items() for n in all_.split("|")}
    right, wrong = 0, []
    for r in db.execute("SELECT id, slug, narrator, text_en, coalesce(flags, '') f FROM hadith WHERE coll IN ('bukhari','muslim','abudawud','tirmidhi','nasai','ibnmajah')"):
        who = names.get((teller(r["narrator"] or "", r["text_en"] or "") or "").lower())
        chains = [store.chain(s[0]) for s in db.execute("SELECT sanad_id FROM chains WHERE hadith_id=?", (r["id"],))] if who else []
        if not chains or "names_differ" in r["f"] or "english_elsewhere" in r["f"]:
            continue  # the page itself says that the English names someone else there
        # one Companion often tells it from another, so he may stand below the first
        if any(who == store.rawi(i)["name"] for c in chains for i in c):
            right += 1
        else:
            wrong.append(r["slug"])
    # read one by one: he is spoken of, or asks, but does not pass it on
    assert right > 8500 and set(wrong) <= {"abudawud:3932", "abudawud:5044", "muslim:1453d", "tirmidhi:2931", "tirmidhi:2932"}, wrong


def test_an_entry_is_not_given_its_neighbours_chain(db):
    """The library keeps some neighbouring hadith as one record, with all their chains."""
    head = lambda slug: [p["name"] for p in store.companions_of(one(db, "SELECT id FROM hadith WHERE slug=?", slug))]  # noqa: E731
    assert head("bukhari:648") == ["Abu Hurayra"] and head("bukhari:649") == ["'Abd Allah ibn 'Umar"]
    assert head("muslim:2242f") == ["'Abd Allah ibn 'Umar"] and head("muslim:2242g") == ["Abu Hurayra"]
    assert head("abudawud:36") == ["Ruwayfi' ibn Thabit"] and head("tirmidhi:2876") == ["Abu Hurayra"]
    # people whom the library took for someone else
    assert head("nasai:5485") == ["Abu Sa'id al-Khudri"] and head("muslim:2267a") == ["Abu Qatada al-Ansari"] and head("tirmidhi:2369") == ["Abu Hurayra"]


# --- links between things ------------------------------------------------------


def test_anthology_entries_point_to_the_same_narration(db):
    for r in db.execute("SELECT a.slug, a.text_ar a, s.text_ar b FROM hadith a JOIN hadith s ON s.id=a.source_id WHERE a.id % 37 = 0"):
        a, b = set(ar_compare_tokens(r["a"])), set(ar_compare_tokens(r["b"]))
        assert len(a & b) >= min(6, len(a) * 0.4), r["slug"]


def test_the_same_narration_means_the_same_narration():
    """The library files Asma' giving birth on the way to Hajj together with
    'A'isha's own Hajj. They are related, but they are not one narration."""
    p = detail.hadith("ibnmajah:2911")["parallels"]
    near, related = {x["slug"] for x in p["collections"]}, {x["slug"] for x in p["related"]}
    assert "ibnmajah:2912" in near or "ibnmajah:2913" in near
    assert not near & {"malik:20-233", "bukhari:1561", "bukhari:316"} and len(related) > 20
    p = detail.hadith("bukhari:6077")["parallels"]  # not shunning a brother beyond three days
    assert {"muslim:2560a", "abudawud:4911"} <= {x["slug"] for x in p["collections"]}


def test_explanations_belong_to_the_narration(db):
    for r in db.execute("SELECT h.slug, h.text_ar, e.text_ar et FROM sx.explain_link l JOIN hadith h ON h.id=l.hadith_id JOIN sx.explain e ON e.id=l.explain_id WHERE l.hadith_id % 29 = 0"):
        a, b = ar_compare_tokens(r["et"]), set(ar_compare_tokens(r["text_ar"]))
        assert sum(w in b for w in a) / len(a) > 0.55, r["slug"]


def test_links_out_are_well_formed(db):
    ok = re.compile(r"https://sunnah\.com/(?:[a-z0-9]+:\d+[a-z]*|malik/\d+/\d+|muslim/introduction)$")
    assert [r[0] for r in db.execute("SELECT url FROM hadith WHERE url IS NOT NULL") if not ok.match(r[0])] == []


def test_inferred_chains_are_only_used_when_none_is_recorded(db):
    r = db.execute("SELECT i.kg_id, i.path FROM lib.inferred i LIMIT 1").fetchone()
    assert isinstance(json.loads(r["path"]), list)
    assert one(db, "SELECT count(*) FROM lib.inferred i WHERE EXISTS (SELECT 1 FROM kg.sanads s WHERE s.hadith_id=i.kg_id)") == 0


# --- the search data -----------------------------------------------------------


def test_every_vector_belongs_to_the_text_it_stands_for():
    """Each vector is kept with a fingerprint of the text it was made from."""
    from pipeline import embed_corpus as e

    with_fatwas = ("cited", "fatwa", "titles", "fatwa_m") if (e.BUILD / "fatwa.db").exists() else ()
    for job in ("english", "explained", *with_fatwas):
        ids, texts = zip(*e.JOBS[job][0]())
        keys = np.load(e.BUILD / f"vec_{job}_keys.npy")
        assert np.array_equal(keys, e.prints(job, list(texts))) and np.array_equal(np.load(e.BUILD / f"vec_{job}_ids.npy"), np.array(ids)), job
        assert len(np.load(e.BUILD / f"vec_{job}.npy", mmap_mode="r")) == len(ids)


def test_the_lists_of_sayings_and_questions_point_at_the_right_narrations(db):
    """Both were written by hand. Each line names words its narrations must contain."""
    lines = [(" ".join(g[0] for g in groups), slugs, words) for groups, slugs, words in known.KNOWN + known.KNOWN_AR]
    lines += [(qs[0], slugs, words) for qs, slugs, words in asked.lines() if slugs]
    assert len(lines) > 1000
    for what, slugs, words in lines:
        for s in slugs:
            r = db.execute("SELECT narrator || ' ' || text_en FROM hadith WHERE slug=?", (s,)).fetchone()
            assert r, (what, s)
            text = re.sub("[`'‘’]", "", en_fold(r[0]))
            assert any(re.sub("[`'‘’]", "", w) in text for w in words), (what, s, words)


# --- the English text -----------------------------------------------------------


def test_no_grading_or_heading_is_left_in_the_text(db):
    """The source had a few hundred gradings and some of the next headings stuck to the narration."""
    left = re.compile(r"[.!?\"'”’)]\s*\(\s*(?:sahih|hasan|da'?if)(?: (?:mawquf|maqtu|jiddan))?\s*\)?\W*$", re.I)
    q = "SELECT slug, text_en FROM hadith WHERE coll IN ('nasai', 'ibnmajah')"
    assert [r["slug"] for r in db.execute(q) if left.search(r["text_en"]) or "Chatper" in r["text_en"]] == []


def test_gradings_recovered_from_the_text(db):
    q = "SELECT g.label FROM grades g JOIN hadith h ON h.id=g.hadith_id WHERE h.slug=? AND g.grader='Darussalam edition'"
    assert one(db, q, "nasai:2912") == "Sahih" and one(db, q, "nasai:2918") == "Da'if"


def test_a_published_weak_is_never_passed_over(db):
    """Two editions of one scholar's gradings sometimes disagree. If either calls
    a narration weak, it is not listed as simply authentic."""
    q = """SELECT h.slug FROM hadith h WHERE h.basis='scholars' AND h.tier <= 2
           AND EXISTS (SELECT 1 FROM grades g WHERE g.hadith_id=h.id AND g.kind='scholar' AND g.cls IN ('daif', 'daif_jiddan', 'mawdu'))"""
    assert db.execute(q).fetchall() == []
    assert one(db, "SELECT tier FROM hadith WHERE slug='ibnmajah:399'") == 3


def test_every_label_that_states_a_ruling_is_understood(db):
    odd = {r[0] for r in db.execute("SELECT DISTINCT label FROM grades WHERE cls IS NULL AND kind='scholar' AND label<>''")}
    # these say who the narrators are or whose words they report, not how sound the narration is
    assert odd <= {"Maqtu", "Maqtu'", "Its narrators are reliable", "On its narrators", "A Companion's words", "A Successor's words"}, odd


def test_chain_only_entries_are_marked(db):
    assert 1500 < one(db, "SELECT count(*) FROM hadith WHERE flags LIKE '%chain%'") < 2000
    assert "another chain" in detail.hadith("muslim:538b")["notes"][0]
