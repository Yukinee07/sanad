"""The server as a visitor's browser meets it."""

import re

import pytest

from app import store


def get(client, url, status=200, **params):
    r = client.get(url, params=params)
    assert r.status_code == status, (url, params, r.text[:200])
    return r.json()


@pytest.fixture(scope="module")
def prayer(client):
    return get(client, "/api/search", q="prayer")


def test_results_are_grouped_from_most_to_least_authentic(prayer):
    tiers = [t["tier"] for t in prayer["tiers"]]
    # an ungraded narration stands between those scholars differ on and those they call weak
    assert store.SHELVES == (1, 2, 3, 6, 4, 5) and tiers == [t for t in store.SHELVES if t in tiers] and tiers[0] == 1 and len(tiers) >= 4
    for t in prayer["tiers"]:
        assert t["items"] and all(i["tier"] == t["tier"] for i in t["items"])
        rel = [i["relevance"] for i in t["items"]]
        assert rel == sorted(rel, reverse=True)


def test_a_topic_brings_up_everything_filed_under_it(client, prayer):
    assert prayer["total"] >= 2500 and prayer["confident"]
    assert {"bukhari", "muslim", "abudawud", "tirmidhi", "nasai", "ibnmajah", "malik"} <= {b["coll"] for b in prayer["books"]}
    b = prayer["books"][0]
    assert get(client, f"/api/collections/{b['coll']}/{b['book']}")["count"] == b["n"]
    assert get(client, "/api/search", q="can i pray without wudhu")["books"] == []  # a question, not a topic


def test_a_word_with_two_meanings_does_not_mix_topics(client):
    d = get(client, "/api/search", q="fasting")
    assert all("Holding" not in b["en"] for b in d["books"]) and d["books"][0]["en"] == "Fasting"
    d = get(client, "/api/search", q="wills")
    assert d["total"] < 250 and any(b["en"].startswith("Wills") for b in d["books"])
    assert all("Patients" != b["en"] for b in get(client, "/api/search", q="patience")["books"])


def test_the_same_topic_in_other_words(client, prayer):
    assert get(client, "/api/search", q="namaz")["total"] >= 2500
    assert get(client, "/api/search", q="الصلاة")["total"] >= 2000
    assert get(client, "/api/search", q="hadith about prayer")["total"] >= 2500


@pytest.mark.parametrize("q,word", [("is cryptocurrency halal or haram", "cryptocurrency"), ("can i pray on an airplane", "airplane"), ("كيف أصلح سيارتي", "سيارتي")])
def test_it_says_when_no_narration_mentions_something(client, q, word):
    d = get(client, "/api/search", q=q)
    assert word in d["absent"]
    assert not d["confident"] and not d["answer"]


def test_a_misspelling_is_not_called_absent(client):
    assert get(client, "/api/search", q="how to make wuddhu")["absent"] == []


def test_an_entry_that_only_records_a_chain_never_stands_alone(client, prayer):
    for t in prayer["tiers"]:
        for i in t["items"]:
            assert "same chain of transmitters" not in i["en"][:160], i["slug"]


def test_the_compilers_remarks_are_not_quoted_as_hadith(client):
    for q in ("do i need ghusl after a wet dream", "selling something without telling the buyer its damaged", "is it sunnah to do umrah"):
        for a in get(client, "/api/search", q=q)["answer"]:
            assert not re.search(r"(?<!b\. )(?<!bin )(?<!ibn )\bMalik (?:said|spoke|, speaking)|Abu Dawud said|Commentary", a["text"][40:]), (q, a["slug"])


def test_paging_reaches_everything_once(client, prayer):
    t = next(t for t in prayer["tiers"] if t["count"] > 25)
    seen, at = [], 0
    while at < t["count"]:
        page = get(client, "/api/search", q="prayer", tier=t["tier"], offset=at, limit=50)
        assert page["items"], at
        seen += [i["slug"] for i in page["items"]]
        at += len(page["items"])
    assert len(seen) == t["count"] == len(set(seen))


@pytest.mark.parametrize("q", ["how should i treat my parents", "is backbiting a sin", "what breaks the fast", "can i pray without wudhu", "who are the people allah will shade"])
def test_answers_are_exact_quotations_from_acceptable_narrations(client, q):
    d = get(client, "/api/search", q=q)
    assert d["answer"], q
    for a in d["answer"]:
        full = get(client, f"/api/hadith/{a['slug']}")
        assert full["en"][a["start"] : a["end"]] == a["text"] and a["tier"] <= 2
        # a short narration is never cut, except for a remark by the compiler that follows it
        if len(full["en"].split()) <= 85:
            assert a["start"] == 0
            left_out = full["en"][a["end"] :].strip()
            assert not left_out or re.match(r"[\W_]*(?:He said:?[\]\s]*)?(?:\(?Another chain|Malik|Yahya|Abu |At-Tirmidhi|This |There (?:is|are)|Commentary|Note)", left_out), (a["slug"], left_out[:80])
        assert a["before"] == (a["start"] > 0) or not full["en"][: a["start"]].strip()


def test_a_refuted_claim_is_not_quoted_alone(client):
    """In al-Bukhari 511 'A'isha repeats a claim in order to reject it."""
    for q in ("prayer", "what annuls the prayer", "does a dog passing annul the prayer"):
        for a in get(client, "/api/search", q=q)["answer"]:
            if "annulled by a dog" in a["text"]:
                assert "I saw the Prophet" in a["text"], q


@pytest.mark.parametrize(
    "q,slug",
    [
        ("bukhari 1", "bukhari:1"), ("Sahih al-Bukhari 1", "bukhari:1"), ("sahih muslim 8a", "muslim:8a"), ("muslim 2564", "muslim:2564a"),
        ("Abu Dawud 61", "abudawud:61"), ("tirmidhi:2516", "tirmidhi:2516"), ("ibn majah 224", "ibnmajah:224"), ("Muwatta Malik 15/43", "malik:15-43"),
        ("malik book 15 hadith 43", "malik:15-43"), ("hadith number 2010 of bukhari", "bukhari:2010"), ("hadith 2564 from sahih muslim", "muslim:2564a"),
        ("صحيح البخاري 1", "bukhari:1"), ("صحيح مسلم ٢٥٦٤", "muslim:2564a"), ("سنن أبي داود 61", "abudawud:61"),
    ],
)
def test_a_reference_opens_that_hadith(client, q, slug):
    assert get(client, "/api/search", q=q)["exact"]["slug"] == slug


def test_a_number_that_does_not_exist_is_said_to_be_missing(client):
    d = get(client, "/api/search", q="muslim 99999")
    assert d["exact"] is None and d["no_such"]["num"] == "99999" and d["no_such"]["coll"] == "muslim" and d["no_such"]["last"] > 3000 and d["total"] == 0


def test_words_that_only_look_like_a_reference(client):
    d = get(client, "/api/search", q="how many muslims 5")
    assert d["exact"] is None and d["no_such"] is None


def test_a_question_may_name_the_collection(client):
    d = get(client, "/api/search", q="hadith in bukhari about prayer")
    assert d["only"]["id"] == "bukhari" and d["only"]["about"] == "prayer" and d["total"] > 200
    assert {i["coll"] for t in d["tiers"] for i in t["items"]} == {"bukhari"}
    more = get(client, "/api/search", q="hadith in bukhari about prayer", tier=1, offset=20, limit=5)
    assert more["count"] == d["tiers"][0]["count"] and {i["coll"] for i in more["items"]} == {"bukhari"}
    assert get(client, "/api/search", q="how many hadith are in bukhari")["only"] is None


def test_odd_spelling_is_read_and_said(client):
    d = get(client, "/api/search", q="praier")
    assert d["respelt"] == {"praier": "prayer"} and d["total"] >= 2500
    d = get(client, "/api/search", q="combien faut-il manger")  # French, not English with mistakes
    assert d["respelt"] == {} and d["answer"][0]["slug"] == "tirmidhi:2380"


def test_a_disputed_saying_is_shown_as_what_it_is(client):
    """People quote these every day. The page must give the grading, not an answer beside it."""
    for q, slug, tiers in (("the scholars are the heirs of the prophets", {"abudawud:3641"}, (3,)), ("the most hated of permissible things to allah is divorce", {"ibnmajah:2018", "abudawud:2178"}, (3, 4)), ("yasin is the heart of the quran", {"tirmidhi:2887"}, (4, 5))):
        d = get(client, "/api/search", q=q)
        assert d["closest_weak"]["slug"] in slug and d["closest_weak"]["tier"] in tiers and d["answer"] == [], q
    d = get(client, "/api/search", q="be mindful of allah and allah will protect you")
    assert d["closest_weak"] is None and d["answer"][0]["slug"] == "tirmidhi:2516"


@pytest.mark.parametrize(
    "q", ["is smoking haram", "is bitcoin halal", "is abortion haram", "can i donate my organs", "can i celebrate christmas", "is insurance haram", "when did imam bukhari die", "what does sahih mean", "best pizza in town", "how to fix my car"]
)
def test_it_does_not_answer_what_no_narration_speaks_to(client, q):
    d = get(client, "/api/search", q=q)
    assert not d["confident"] and d["answer"] == [] and d["closest_weak"] is None


@pytest.mark.parametrize(
    "q,slug",
    [
        ("is mortgage haram", "muslim:1598"), ("can i keep a dog in the house", "bukhari:5480"), ("i want to die", "bukhari:5671"), ("is adoption allowed", "bukhari:6766"), ("what should a man look for in a wife", "bukhari:5090"),
        ("ماذا أفعل عندما أغضب", "bukhari:6116"), ("quels sont les signes d'un hypocrite", "bukhari:33"),
    ],
)
def test_everyday_questions_reach_the_narration(client, q, slug):
    said = [a["slug"] for a in get(client, "/api/search", q=q)["answer"]]
    assert slug in said, said


def test_the_same_question_always_gets_the_same_answer(client):
    from app import main

    for q in ("how should i treat my neighbour", "الصبر على البلاء"):
        first = get(client, "/api/search", q=q)
        main._first_page.cache_clear()
        main.engine.cache.clear()
        assert get(client, "/api/search", q=q) == first


def test_a_pasted_narration_is_found_by_its_own_words(client):
    ar = get(client, "/api/hadith/bukhari:13")["ar"]
    for q in (ar, ar[ar.index("لاَ") :] if "لاَ" in ar else ar):
        d = get(client, "/api/search", q=q)
        first = [i["slug"] for t in d["tiers"][:1] for i in t["items"][:3]] + [i["slug"] for i in [d["exact"]] if i]
        assert "bukhari:13" in first or "muslim:45a" in first, first


def test_arabic_and_other_languages(client):
    d = get(client, "/api/search", q="ما حكم الغيبة")
    assert d["lang"] == "ar" and d["total"] > 0
    said = " ".join(i["en"].lower() for t in d["tiers"] for i in t["items"])
    assert "backbit" in said
    fr = get(client, "/api/search", q="le jeûne du ramadan")
    assert "fast" in " ".join(i["en"].lower() for t in fr["tiers"][:1] for i in t["items"])


def test_an_arabic_question_is_answered_in_arabic(client):
    for q in ("ماذا أفعل عندما أغضب", "العلماء ورثة الأنبياء", "ما حكم الغيبة"):
        d = get(client, "/api/search", q=q)
        for a in d["answer"]:
            full = get(client, f"/api/hadith/{a['slug']}")["ar"]
            assert a["ar"] and a["ar"] in full and not a["ar"].startswith(("حَدَّثَنَا", "أَخْبَرَنَا", "رضى", "رَضِيَ")), a["slug"]
    assert all(a["ar"] is None for a in get(client, "/api/search", q="what should i do when i am angry")["answer"])


def test_filters(client, prayer):
    d = get(client, "/api/search", q="prayer", coll="tirmidhi")
    assert d["total"] and all(i["coll"] == "tirmidhi" for t in d["tiers"] for i in t["items"])
    d = get(client, "/api/search", q="prayer", prophetic=True)
    assert all(i["type"] in ("marfu", "qudsi", None) for t in d["tiers"] for i in t["items"])
    assert get(client, "/api/search", q="prayer", coll="nonsense")["total"] == prayer["total"]


def test_an_anthology_can_be_searched_on_its_own(client):
    """Most of its entries stand behind the source they were taken from."""
    d = get(client, "/api/search", q="patience", coll="riyadussalihin")
    assert d["total"] >= 15 and all(i["coll"] == "riyadussalihin" for t in d["tiers"] for i in t["items"])


@pytest.mark.parametrize("q", ["", "   ", '"', "%", "???", "؟؟؟", "* ^ : -", "🙂", "\u200f\u200e", "x" * 4001])
def test_unusable_questions_are_refused(client, q):
    get(client, "/api/search", 422, q=q)


@pytest.mark.parametrize("q", ["'; DROP TABLE hadith;--", "a OR b AND NOT c", "NEAR(", "<script>alert(1)</script>", "100%", "prayer\0fasting", "صَلَاة " * 300, "🙂 prayer 🙂", "a" * 4000, "what " * 700, "\ud83d prayer".encode("utf-8", "replace").decode()])
def test_odd_input_is_harmless(client, q):
    get(client, "/api/search", q=q)


@pytest.mark.parametrize("url", ["/api/narrator/99999999999999999999", "/api/library/99999999999999999999", "/api/routes/99999999999999999999", "/api/collections/bukhari/99999999999999999999"])
def test_numbers_beyond_all_bounds_are_refused(client, url):
    get(client, url, 422)
    get(client, "/api/routes/1", 422, scope="none")


def test_narration_page(client):
    h = get(client, "/api/hadith/bukhari:1")
    assert h["verdict"]["tier"] == 1 and h["tree"]["chains"] == 1 and h["url"] == "https://sunnah.com/bukhari:1"
    assert h["from"][0]["name"] == "'Umar ibn al-Khattab"
    assert get(client, "/api/hadith/BUKHARI:1")["slug"] == "bukhari:1"


def test_known_problems_are_stated_on_the_page(client):
    assert "different narrator" in get(client, "/api/hadith/bukhari:2715")["notes"][0]
    assert get(client, "/api/hadith/bukhari:2715")["from"][0]["name"].startswith("Jarir")
    assert "does not belong" in get(client, "/api/hadith/abudawud:4551")["notes"][0]


def test_disagreement_is_shown_not_averaged(client):
    h = get(client, "/api/hadith/ibnmajah:4102")
    assert h["verdict"]["tier"] == 3 and {g["by"] for g in h["grades"]} >= {"Al-Albani", "Zubair Ali Zai", "Shu'ayb al-Arna'ut"}


def test_routes_and_people(client):
    g = get(client, "/api/hadith/bukhari:1")["record"]
    six, all_ = get(client, f"/api/routes/{g}"), get(client, f"/api/routes/{g}", scope="all")
    assert 20 <= six["total"] < all_["total"]
    for r in (six, all_):
        ids = {n["id"] for n in r["nodes"]}
        assert all(e["from"] in ids and e["to"] in ids for e in r["edges"])
        depth = {n["id"]: n["depth"] for n in r["nodes"]}
        assert all(depth[e["from"]] < depth[e["to"]] for e in r["edges"])
    one = get(client, f"/api/routes/{g}", scope="all", companion=all_["companions"][0]["id"])
    assert one["total"] == all_["companions"][0]["routes"]
    assert sum(c["routes"] for c in all_["companions"]) <= all_["total"]  # a few stop before a Companion
    n = get(client, "/api/narrator/3443")
    assert n["name"] == "Sufyan ibn 'Uyayna al-Hilali" and n["said"] and n["teachers"] and n["students"]


@pytest.mark.parametrize("url", ["/api/hadith/bukhari:0", "/api/hadith/x", "/api/hadith/' OR 1=1", "/api/narrator/30002", "/api/narrator/999999", "/api/library/0", "/api/collections/none", "/api/collections/bukhari/999", "/api/nothing"])
def test_missing_things_are_404(client, url):
    get(client, url, 404)


def test_library_record(client):
    h = get(client, "/api/library/1")
    assert h["core"]["slug"] == "bukhari:1" and h["tree"]


def test_browsing(client):
    d = get(client, "/api/collections")
    assert len(d["collections"]) == 17
    assert sum(sum(c["tiers"].values()) for c in d["collections"]) == d["stats"]["entries"]
    b = get(client, "/api/collections/bukhari")
    assert b["books"][0]["en"] == "Revelation"
    p = get(client, "/api/collections/bukhari/1", limit=5)
    assert [i["slug"] for i in p["items"]][:2] == ["bukhari:1", "bukhari:2"]


def test_only_the_site_itself_is_served(client):
    for path in ("/../app/main.py", "/..%2f..%2fpyproject.toml", "/%2e%2e/%2e%2e/pyproject.toml", "/assets/../../../pyproject.toml"):
        r = client.get(path)
        assert "hadith-search" not in r.text and "FastAPI" not in r.text


def test_nothing_but_the_site_answers(client):
    for path in ("/docs", "/redoc", "/openapi.json"):
        assert "swagger" not in client.get(path).text.lower() and '"openapi"' not in client.get(path).text
    assert client.get("/assets/old-build.js").status_code == 404
    page = client.get("/hadith/bukhari:1")
    assert page.status_code == 200 and "<div id=" in page.text
    assert "default-src 'self'" in page.headers["Content-Security-Policy"] and page.headers["X-Content-Type-Options"] == "nosniff"


def test_summaries_are_off(client):
    assert client.post("/api/summary", params={"q": "prayer"}).status_code == 404


def test_other_sites_cannot_use_the_engine_of_a_public_site(client, monkeypatch):
    from app import main

    monkeypatch.setattr(main, "PAGES", ["https://pages.example"])
    ask = lambda **h: client.get("/api/stats", headers=h).status_code
    assert ask() == 200 and ask(origin="https://pages.example") == 200 and ask(origin="http://testserver") == 200
    assert ask(origin="https://another.example") == 403
