"""The language a visitor chooses: how the question is read, and what is shown.

The questions in Urdu, Malay and Manglish have the right answers of the English questions
they were written after. What was measured is in docs/METHODOLOGY.md; the floors here sit
a little under it."""

import re

import numpy as np
import pytest

from app import malay, store
from app.text import is_arabic, is_urdu, ur_query_terms
from pipeline.gold import chosen

needs_urdu = pytest.mark.skipif(not (store.BUILD / "urdu.db").exists(), reason="built without the Urdu translations")
needs_malay = pytest.mark.skipif(not malay.here(), reason="without the program that reads Malay")


def get(client, status=200, **params):
    r = client.get("/api/search", params=params)
    assert r.status_code == status, r.text[:300]
    return r.json()


@needs_urdu
@needs_malay
@pytest.mark.parametrize("lang,top3,top10", [("ur", 0.85, 0.88), ("ms", 0.88, 0.92), ("mg", 0.66, 0.82)])
def test_the_narration_people_want_is_near_the_top(client, lang, top3, top10):
    from app import main

    at = []
    for q in chosen("tune"):
        if q["lang"] == lang and q["kind"] == "specific":
            hits = [bool({x["id"], *x["also"]} & q["key"]) for x in main.engine.search(q["query"], q["tongue"]).items]
            at.append(hits.index(True) if True in hits else 999)
    assert np.mean(np.array(at) < 3) >= top3 and np.mean(np.array(at) < 10) >= top10, at


@needs_urdu
@pytest.mark.parametrize("q", ["میرا کمپیوٹر کیوں سست ہے", "بہترین موبائل فون کون سا ہے"])
def test_urdu_admits_when_there_is_no_answer(client, q):
    d = get(client, q=q, tongue="ur")
    assert not d["confident"] and not d["answer"]


@needs_malay
@pytest.mark.parametrize("q", ["kenapa komputer saya lambat", "resepi nasi lemak"])
def test_malay_admits_when_there_is_no_answer(client, q):
    d = get(client, q=q, tongue="ms")
    assert not d["confident"] and not d["answer"]


@needs_malay
def test_only_the_question_is_translated(client):
    d = get(client, q="i terlepas subuh because oversleep, now how", tongue="ms")
    assert "fajr" in d["translated"].lower()
    for t in d["tiers"]:
        for c in t["items"]:
            row = store.db().execute("SELECT text_en, text_ar FROM hadith WHERE slug=?", (c["slug"],)).fetchone()
            assert (c["en"], c["ar"]) == (row["text_en"], row["text_ar"])


def test_other_languages_are_not_translated(client):
    for q, tongue in (("patience", "en"), ("صبر", "ar"), ("صبر", "ur"), ("patience", "")):
        assert get(client, q=q, tongue=tongue)["translated"] == ""
    get(client, 422, q="patience", tongue="xx")


@needs_urdu
def test_the_urdu_shown_is_the_text_of_the_source(client):
    d = get(client, q="والدین کے ساتھ اچھا سلوک", tongue="ur")
    cards = [c for t in d["tiers"] for c in t["items"] if c["ur"]]
    assert len(cards) >= 8
    for c in cards:
        assert is_arabic(c["ur"]["text"]) and not re.search(r"<[a-z]", c["ur"]["text"])
        page = client.get(f"/api/hadith/{c['slug']}").json()
        assert page["ur"] == c["ur"]


@needs_urdu
def test_a_translation_that_did_not_fit_its_entry_is_gone():
    c = store.db()
    i = c.execute("SELECT id FROM hadith WHERE slug='tirmidhi:1906'").fetchone()[0]
    assert c.execute("SELECT 1 FROM ux.urdu WHERE hadith_id=?", (i,)).fetchone() is None  # its Urdu told of three prayers that are accepted
    ids = set(np.load(store.BUILD / "vec_urdu_ids.npy").tolist())
    assert ids == {r[0] for r in c.execute("SELECT hadith_id FROM ux.urdu")}


def test_the_letters_typed_decide_where_they_cannot_be_the_chosen_language(client):
    from app import main

    chosen_as = main.engine.chosen
    assert chosen_as("کیا بلی پالنا جائز ہے", "en") == "ur" and chosen_as("نماز", "ur") == "ur"
    assert chosen_as("الصلاة", "ms") == "ar" and chosen_as("sabar", "ms") == "ms" and chosen_as("patience", "en") == "en"


def test_a_reference_works_in_every_language(client):
    for tongue in ("", "en", "ar", "ur", "ms"):
        assert get(client, q="bukhari 1", tongue=tongue)["exact"]["slug"] == "bukhari:1"


def test_words_that_say_nothing_are_left_out_of_an_urdu_search():
    assert ur_query_terms("کیا بلی پالنا جائز ہے") == ur_query_terms("بلی پالنا")
    assert is_urdu("کیا بلی پالنا جائز ہے")


def test_the_word_list_leaves_other_words_alone():
    assert malay.ready("kelebihan hari Jumaat") == "virtue hari Jumaat"
    assert malay.ready("solatlah") == "solatlah"
