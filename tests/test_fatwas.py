"""The fatwas: that they are shown as published, and that their citations lead to the right narrations."""

import json
import re
from pathlib import Path

import pytest

from app import fatwas, store
from app.fatwas import excerpt, opens, paragraphs
from pipeline.citations import citations, quotations
from pipeline.arabic import Texts
from pipeline.fatwas import author_note, authors, contents, deoband, filed, headline, written_by
from pipeline.link import counts, plain_name, stems

GOLD = Path(__file__).parent / "gold"
need = pytest.mark.skipif(not (store.BUILD / "fatwa.db").exists(), reason="the fatwas have not been built")
squeeze = lambda s: re.sub(r"\s+", " ", s).strip()  # noqa: E731


# --- reading what the bodies published --------------------------------------


def test_a_table_of_contents_becomes_headings():
    heads, text = contents("Table Of Contents What is it? Is it allowed? What is it? It is a loan. Is it allowed? No.")
    assert heads == ["What is it?", "Is it allowed?"] and text == "What is it? It is a loan. Is it allowed? No."
    heads, text = contents("Table Of Contents The first ruling Another matter Firstly: The first ruling It is so. Another matter That too.")
    assert heads == ["The first ruling", "Another matter"] and text.startswith("Firstly: The first ruling It is so.")
    plain = "Table Of Contents of a book is what you ask about, and there is nothing wrong with it."
    assert contents(plain) == ([], plain)


def test_the_author_is_who_signed_it_not_who_approved_it():
    known = authors(["Ustadha Shazia Ahmad"] * 3 + ["Shaykh Faraz Rabbani"] * 3 + ["Shaykh Abdul-Rahim Reasat"] * 3 + ["Shaykh Faraz Rabbani Ustadha Shazia Ahmad lived in Damascus, Syria"] * 9)
    assert set(known) == {"shazia ahmad", "faraz rabbani", "abdulrahim reasat"}
    a = "It is allowed. [Ustadha] Shazia Ahmad Checked and Approved by Shaykh Faraz Rabbani"
    assert written_by(a, "Shaykh Faraz Rabbani", known) == "Ustadha Shazia Ahmad"
    assert written_by("Answered by Shaykh Abdul-Rahim Reasat Question Is it so? Yes.", "", known) == "Shaykh Abdul-Rahim Reasat"
    assert written_by("May Allah bless you. [Shaykh] Abdul-Rahim Checked and Approved by Shaykh Faraz Rabbani", "", known) == "Shaykh Abdul-Rahim Reasat"
    assert written_by("It is allowed.", "someone", known) == ""


def test_the_biography_is_taken_off_the_answer():
    a = "Yes, it is allowed as long as it is clean and nobody is harmed by it. [Shaykh] Yusuf Weltch Checked and Approved by Shaykh Faraz Rabbani"
    bio = "Shaykh Yusuf Weltch teaches Arabic, Islamic law, and spirituality."
    assert author_note(f"{a} {bio}", "Shaykh Yusuf Weltch") == (a, bio)
    assert author_note(a, "Shaykh Yusuf Weltch") == (a, "")


def test_an_answer_begins_after_the_greetings():
    for greeting in (
        "All perfect praise be to Allaah, the Lord of the worlds. I testify that there is none worthy of worship except Allaah, and that Muhammad, ﷺ, is His slave and Messenger.\n\n",
        "In the Name of Allah, the Most Merciful and Compassionate Thank you for your question. ",
        "Wa alaikum assalam wa rahmatullahi wa barakatuh, I pray this finds you in the best of health and faith. ",
    ):
        a = greeting + "It is permissible for a traveller to shorten the prayer."
        assert a[opens(a) :].startswith("It is permissible"), greeting
    a = "Answered by Shaykh Irshaad Sedick Question Can I pray sitting down on a train? Yes, if you cannot stand safely."
    assert a[opens(a, "Can I pray sitting down on a train?", (), "Shaykh Irshaad Sedick") :].startswith("Yes, if you cannot")
    plain = "It is not allowed. Allah says so."
    assert opens(plain) == 0


def test_paragraphs_change_nothing_but_white_space():
    a = "Firstly: This is so. " + "It is a sentence of some length that goes on for a while. " * 12 + 'He said: "One. Two. Three." Secondly: That is so. (1) One thing. (2) Another thing.'
    q = quotations(a)
    parts = paragraphs(a, [], q)
    assert squeeze(" ".join(a[s:e] for _, s, e in parts)) == squeeze(a) and len(parts) >= 4
    assert not any(s < p < e for _, p, _ in parts for s, e in q), "a quotation must not be cut in two"


def test_an_answer_from_deoband_begins_after_the_file_number():
    for heading, date in (
        ("بسم الله الرحمن الرحيم\n\nFatwa ID: 1109-1102/B=12/1437\n\n", "12/1437 AH"), ("بسم الله الرحمن الرحيم\n\nفتوی(ھ): 1569=1169-8/1431", "8/1431 AH"), (": 221-188/ =4/1436-U", "4/1436 AH"),
        ("7-6 /N= 1/1439 Fatwa:\n\n", "1/1439 AH"), ("فتوی: 790=790/م ", ""), ("Bismillah al-Rahman al-Rahim !\n\n(Fatwa: 1020/1016/L=9/1438)\n\n", "9/1438 AH"), ("", ""),
    ):
        text = heading + "مذکورہ صورت میں نکاح درست ہے۔"
        at, found = filed(text)
        assert text[at:].startswith("مذکورہ صورت") and found == date, heading
    assert filed("10-15 منٹ تک انتظار کریں")[0] == 0, "a number in the answer is not a file number"


def test_a_question_without_a_title_gives_its_first_words():
    assert headline("Assalamu Alaikum Mufti sahab, Is it allowed to eat shark? Please reply soon.") == "Is it allowed to eat shark?"
    assert headline("السلام علیکم، کیا شارک کھانا جائز ہے؟ جلد جواب دیں۔") == "کیا شارک کھانا جائز ہے؟"
    long = headline("I got married in January and my wife left the house after three months because of differences between us and our families over money")
    assert long.endswith(" …") and len(long.split()) == 17


def test_a_record_from_deoband_is_read():
    r = {"url": "https://darulifta-deoband.com/home/ur/nikah/41062", "language": "ur", "title": "نکاح کے بارے میں ایک...", "question": "نکاح کے بارے میں ایک سوال ہے کہ گواہ کتنے ہوں؟", "date": "01-Sep-2020",
         "answer": "بسم الله الرحمن الرحيم\nFatwa : 9-9/B=2/1440\n <!-- /* Font Definitions */ -->دو گواہ ضروری\nہیں۔\nواللہ تعالیٰ اعلم\nدارالافتاء،\nدارالعلوم دیوبند"}
    f = deoband(r)
    assert (f.num, f.lang, f.date) == ("41062", "ur", "2/1440 AH") and f.title == "نکاح کے بارے میں ایک سوال ہے کہ گواہ کتنے ہوں؟"
    assert f.answer[f.opens :].startswith("دو گواہ ضروری ہیں۔\n\nواللہ") and "Font" not in f.answer
    assert deoband({**r, "url": None}) is None, "without an address nobody can look it up"


# --- what is quoted in Arabic ---------------------------------------------------


@pytest.fixture(scope="module")
def texts():
    import sqlite3

    return Texts(sqlite3.connect(f"file:{(store.BUILD / 'core.db').as_posix()}?mode=ro", uri=True))


def slugs(texts, answer):
    one = lambda i: store.db().execute("SELECT slug FROM hadith WHERE id=?", (i,)).fetchone()[0]  # noqa: E731
    return [{one(i): named for i, named in hits.items()} for *_, hits, _ in texts.link(answer)]


@need
def test_a_hadith_quoted_in_arabic_is_found_in_the_book_that_is_named(texts):
    a = "حدیث شریف میں ہے: ”من أحدث في أمرنا ہذا ما لیس فیہ فہو ردٌ“ (صحیح البخاری، رقم: ۲۶۹۷ ط: دار طوق النجاة) اس لیے اس کو ترک کرنا چاہیے۔"
    assert slugs(texts, a) == [{"bukhari:2697": 1}]
    a = "سنن ابن ماجہ میں ہے: \"عن أبي صرمة، عن رسول الله صلى الله عليه وسلم، قال: من ضار أضر الله به، ومن شاق شق الله عليه\"."
    assert slugs(texts, a) == [{"ibnmajah:2342": 1}]
    a = "عن جابر قال: لعن رسول اللہ صلی اللہ علیہ وسلم آکل الربا وموکلہ وکاتبہ وشاہدیہ وقال: ھم سواء۔ رواہ مسلم (مشکاة: ۲۴۴)"
    assert slugs(texts, a) == [{"muslim:1598": 1}], "Mishkat quotes it from Muslim"


@need
def test_what_only_looks_like_a_quotation_is_left_alone(texts):
    for a in (
        "الإصابة میں ہے: هشام بن حكيم بن حزام بن خويلد بن أسد بن عبد العزى بن قصي القرشي الأسدي",  # names
        "انہوں نے خطبہ دیا: فحمد الله وأثنى عليه ثم قال: أيها الناس! توبوا إلى الله توبة نصوحا، فليس من عبد",  # a phrase that opens many reports
        "قرآن میں ہے: إن الله لا يغفر أن يشرك به ويغفر ما دون ذلك لمن يشاء",  # a verse
        "اذان کے کلمات یہ ہیں: حي على الصلاة حي على الصلاة حي على الفلاح حي على الفلاح",  # the call to prayer
        "نماز کے بعد دعا کرنا جائز ہے، البتہ اس کو لازم سمجھنا درست نہیں۔",
    ):
        assert slugs(texts, a) == [], a


# --- finding the citations ----------------------------------------------------


def books(c):
    return [(b, n) for b, n, *_ in c.books]


def test_the_ways_a_source_is_named():
    (c,) = citations("The Prophet, ﷺ, said: “Whoever keeps a dog, except for herding, will lose reward.” [Al-Bukhari and Muslim]")
    assert c.text.startswith("Whoever keeps a dog") and books(c) == [("bukhari", None), ("muslim", None)]
    (c,) = citations("Al-Bukhaari (1903) and Muslim (45) narrated from Abu Hurayrah that the Prophet said: “Whoever does not give up false speech, Allah has no need of it.” That is all.")
    assert books(c) == [("bukhari", 1903), ("muslim", 45)] and c.text.startswith("Whoever does not give up")
    (c,) = citations("It was narrated that he said: “The pens have been lifted and the pages have dried.” (Narrated by al-Tirmidhi, 2516; classed as saheeh by al-Albaani)")
    assert books(c) == [("tirmidhi", 2516)]
    a, b = citations("He said: “Actions are but by intentions, and each has what he intended.” Narrated by al-Bukhari (1). And: “Do not become angry, do not become angry.” Narrated by al-Bukhari (6116).")
    assert books(a) == [("bukhari", 1)] and books(b) == [("bukhari", 6116)]


def test_what_is_not_a_hadith_is_left_alone():
    assert not citations("Allah says: “And whoever fears Allah, He will make a way out for him.” [al-Talaq 65:2]")
    assert not citations("Every Muslim should pray, and a Muslim, wherever he is, should be kind to his neighbours.")
    assert not citations("Imam Ahmad and others held that it is allowed to do so while travelling.")


def test_names_and_numbers_are_read_alike():
    assert plain_name("Abu Hurayrah") == plain_name("Abu Huraira") and plain_name("‘Aa’ishah") == plain_name("Aisha")
    assert counts("Three are the signs of a hypocrite") == {3} and counts("There are four characteristics") == {4}
    assert stems("Allaah fasting prayers") == stems("Allah fasts prayer")


# --- the built data -------------------------------------------------------------


@need
def test_every_fatwa_is_whole(db):
    n = {r[0]: r[1] for r in db.execute("SELECT body, count(*) FROM fx.fatwa GROUP BY 1")}
    assert set(n) == set(fatwas.BODIES) and n["islamqa"] > 15000 and n["islamweb"] > 28000 and n["seekers"] > 16000 and n["daralifta"] > 1900 and n["deoband"] > 44000 and n["banuri"] > 68000
    one = lambda q: db.execute(q).fetchone()[0]  # noqa: E731
    linked = "body IN (" + ",".join(f"'{b}'" for b in fatwas.ONLY_LINKED) + ")"
    assert one(f"SELECT count(*) FROM fx.fatwa WHERE trim(title)='' OR trim(answer)='' AND NOT {linked} OR url NOT LIKE 'https://%'") == 0
    assert one("SELECT count(*) - count(DISTINCT url) FROM fx.fatwa") == 0
    assert one(f"SELECT count(*) FROM fx.fatwa WHERE NOT {linked} AND (short <= opens OR short > length(answer) OR answer LIKE '%\ufffd%')") <= 6
    assert one("SELECT max(id) FROM fx.fatwa WHERE lang='en'") == one("SELECT count(*) FROM fx.fatwa WHERE lang='en'"), "the English ones come first"
    assert one("SELECT max(length(mufti)) FROM fx.fatwa") < 50, "a scrap of a biography is not a name"


@need
def test_the_words_of_a_body_that_forbids_it_are_nowhere(db, client):
    """Not in the file, which goes to the server, and not on the page."""
    for b in fatwas.ONLY_LINKED:
        assert db.execute("SELECT count(*) FROM fx.fatwa WHERE body=? AND (question<>'' OR answer<>'')", (b,)).fetchone()[0] == 0
        assert db.execute("SELECT count(*) FROM fx.quote q JOIN fx.fatwa f ON f.id=q.fatwa_id WHERE f.body=? AND (q.words<>'' OR q.intro<>'')", (b,)).fetchone()[0] == 0
        num = db.execute("SELECT f.num FROM fx.fatwa f JOIN fx.cites c ON c.fatwa_id=f.id WHERE f.body=? LIMIT 1", (b,)).fetchone()[0]
        d = client.get(f"/api/fatwa/{b}/{num}").json()
        assert d["linked"] and d["title"] and d["url"].startswith("https://") and d["asks"] and d["cited"]
        assert not d["question"] and not d["paras"] and not d["opening"] and not d["about"]


@need
def test_another_body_can_be_linked_to_only(monkeypatch, client, db):
    monkeypatch.setattr(fatwas, "LINKED", {*fatwas.LINKED, "deoband"})
    num = db.execute("SELECT num FROM fx.fatwa WHERE body='deoband' LIMIT 1").fetchone()[0]
    d = client.get(f"/api/fatwa/deoband/{num}").json()
    assert d["linked"] and d["title"] and not d["question"] and not d["paras"] and not d["opening"]


@need
def test_the_page_shows_the_answer_word_for_word(db):
    for (i,) in db.execute("SELECT id FROM fx.fatwa WHERE id % 401 = 7 AND answer<>''"):
        p, r = fatwas.page(i, []), fatwas.row(i)
        shown = "".join(s["t"] for x in p["paras"] for s in x["segs"])
        assert re.sub(r"\s", "", shown) == re.sub(r"\s", "", r["answer"]), (r["body"], r["num"])
        for s in (s for x in p["paras"] for s in x["segs"] if s.get("c")):
            assert all(1 <= n <= len(p["cited"]) for n in s["c"])
        a, b = excerpt(r["answer"], r["opens"], lang=r["lang"])
        assert squeeze(r["answer"][a:b]) == p["opening"]


@need
def test_every_citation_leads_to_a_narration_with_a_text(db):
    q = """SELECT count(*) FROM fx.cites c LEFT JOIN hadith h ON h.id=c.hadith_id LEFT JOIN fx.quote q ON q.id=c.quote_id
           WHERE h.id IS NULL OR q.id IS NULL OR q.fatwa_id<>c.fatwa_id OR h.text_en='' AND (c.how<>'exact' OR h.text_ar='') OR h.source_id IS NOT NULL OR coalesce(h.flags,'') LIKE '%chain%'"""
    assert db.execute(q).fetchone()[0] == 0
    assert db.execute("SELECT count(*) FROM fx.cites WHERE how<>'exact'").fetchone()[0] > 36000
    assert db.execute("SELECT count(*) FROM fx.cites WHERE how='exact'").fetchone()[0] > 20000
    for r in db.execute("SELECT q.start, q.end, q.words, f.answer FROM fx.quote q JOIN fx.fatwa f ON f.id=q.fatwa_id WHERE q.id % 997 = 3 AND f.answer<>''"):
        assert squeeze(r["answer"][r["start"] : r["end"]]).startswith(squeeze(r["words"])[:60])


@need
def test_a_book_that_is_named_is_the_book_that_is_linked(db):
    rows = db.execute("SELECT q.books, h.coll FROM fx.cites c JOIN fx.quote q ON q.id=c.quote_id JOIN hadith h ON h.id=c.hadith_id WHERE c.named=1 AND c.how<>'number'").fetchall()
    assert all(r["coll"] in {b[0] for b in json.loads(r["books"])} for r in rows)


@need
def test_links_read_by_hand_still_hold(db):
    """Sixty links drawn at random and read against both texts, and four that once went wrong."""
    gold = [json.loads(x) for x in (GOLD / "links.jsonl").read_text(encoding="utf-8").splitlines()]
    missing, wrong = [], []
    for g in gold:
        got = {r[0] for r in db.execute(
            "SELECT h.slug FROM fx.fatwa f JOIN fx.quote q ON q.fatwa_id=f.id JOIN fx.cites c ON c.quote_id=q.id AND c.fatwa_id=f.id JOIN hadith h ON h.id=c.hadith_id WHERE f.body=? AND f.num=? AND q.words LIKE ? || '%'",
            (g["body"], g["num"], g["quote"].replace("%", "_")))}
        if g["right"] and g["slug"] not in got:
            missing.append((g["slug"], got))
        if not g["right"] and g["slug"] in got:
            wrong.append(g["slug"])
    assert len(missing) <= 3, missing
    assert len(wrong) <= 1, wrong


@need
def test_links_from_arabic_quotations_still_hold(db):
    """Drawn at random, and among those of which the least was found, and read against the Arabic."""
    gold = [json.loads(x) for x in (GOLD / "links_arabic.jsonl").read_text(encoding="utf-8").splitlines()]
    missing = [g for g in gold if not db.execute(
        "SELECT 1 FROM fx.fatwa f JOIN fx.cites c ON c.fatwa_id=f.id JOIN hadith h ON h.id=c.hadith_id JOIN hadith g ON g.slug=? WHERE f.body=? AND f.num=? AND (h.id=g.id OR h.group_id=g.group_id)", (g["slug"], g["body"], g["num"])).fetchone()]
    assert len(gold) > 100 and len(missing) <= 3, missing


@need
def test_who_cites_a_narration(db):
    every = fatwas.citing("muslim:1598")
    for lang, least in (("en", 60), ("ur", 300)):
        found = every[lang]
        assert len(found) > least and found[0][1] and {fatwas.row(i)["lang"] for i, _ in found} == {lang}
        bodies = {fatwas.row(i)["body"] for i, _ in found}
        assert {fatwas.row(i)["body"] for i, _ in found[: len(bodies)]} == bodies, "every body has a say before one of them has two"
    copy, source = db.execute("SELECT a.slug, b.slug FROM hadith a JOIN hadith b ON b.id=a.source_id WHERE b.slug='muslim:1598'").fetchone()
    assert fatwas.citing(copy) == fatwas.citing(source), "an anthology's copy has the fatwas of its source"
    assert fatwas.citing("nothing:1") == {"en": [], "ur": []}


# --- the running site -------------------------------------------------------------


def ask(client, q, **more):
    r = client.get("/api/search", params={"q": q, **more})
    assert r.status_code == 200, r.text
    return r.json()


@need
def test_what_no_narration_speaks_of_is_answered_by_scholars(client):
    d = ask(client, "is bitcoin halal")
    assert d["absent"] == ["bitcoin"] and not d["confident"]
    assert d["fatwas"]["bodies"] >= 2 and re.search("bitcoin|crypto", d["fatwas"]["items"][0]["title"], re.I)
    assert len({f["body"] for f in d["fatwas"]["items"]}) == len(d["fatwas"]["items"]), "one from each body"


@need
@pytest.mark.parametrize("q", ["how do i fix my laptop screen", "what is the capital of france", "python list comprehension", "bukhari 1", "zzzz qqqq"])
def test_nothing_is_offered_for_what_nobody_was_asked(client, q):
    none = {"count": 0, "bodies": 0, "items": []}
    assert ask(client, q)["fatwas"] == {"lang": "en", **none, "other": {"lang": "ur", **none}}


@need
@pytest.mark.parametrize("q", ["لیپ ٹاپ کی سکرین کیسے ٹھیک کروں", "فرانس کا دارالحکومت کیا ہے", "پائتھن میں لسٹ کیسے بنائیں", "آج موسم کیسا ہے"])
def test_nothing_is_offered_in_urdu_for_what_nobody_was_asked(client, q):
    d = ask(client, q)["fatwas"]
    assert d["lang"] == "ur" and not d["count"] and not d["other"]["count"], [f["title"] for f in d["items"]]


UR = {"کیا بینک میں نوکری کرنا جائز ہے": "بینک|بنک", "روزے میں انجکشن لگوانا کیسا ہے": "انجکشن|انجیکشن|ٹیکہ|ڈرپ", "تین طلاق ایک ساتھ دینے کا حکم": "طلاق", "داڑھی کی شرعی حیثیت": "داڑھی|ڈاڑھی", "استخارہ کرنے کا طریقہ": "استخار",
      "موبائل میں قرآن بغیر وضو پڑھنا": "موبائل|قرآن|وضو", "عورت کا بغیر محرم سفر کرنا": "محرم|سفر", "قسطوں پر چیز خریدنا": "قسط", "نماز میں ہاتھ کہاں باندھنے چاہئیں": "ہاتھ", "بٹ کوائن حلال ہے": "بٹ|کرپٹو|کوئن|کوائن"}


@need
def test_a_question_in_urdu_is_answered_in_urdu_first(client):
    off = []
    for q, about in UR.items():
        d = ask(client, q)["fatwas"]
        assert d["lang"] == "ur" and d["count"] and {f["lang"] for f in d["items"]} == {"ur"} and d["other"]["lang"] == "en", q
        off += [(q, f["title"]) for f in d["items"] if not re.search(about, f["title"])]
    assert len(off) <= 3, off


def test_what_a_question_names():
    from app.glossary import subjects

    for q, wanted in (("کتے کو گھر میں رکھنا", ["dog"]), ("بالوں کو کالا رنگ کرنا", ["hair", "black"]), ("والدین کی نافرمانی کا گناہ", ["parents"]), ("عقیقہ کب کرنا چاہیے", ["aqiqah"]),
                      ("کیا میں اپنے بھائی کو زکوٰۃ دے سکتا ہوں", ["brother", "zakat"]), ("هل يجوز إعطاء الزكاة للأخ", ["brother", "zakat"]), ("هل التدخين حرام", ["smoking"]),
                      ("گاڑی کا ٹائر کیسے بدلیں", []), ("is it allowed to keep a dog", ["كتا"]), ("what breaks wudu", ["وضو"]), ("will it rain at night", []), ("can i give zakat to my brother", ["زكات", "بهايي"])):
        found = subjects(q)
        assert len(found) == len(wanted) and all(any(w in english for english in found) for w in wanted), (q, found)


@need
@pytest.mark.parametrize("q, only", [("کتے کو گھر میں رکھنا", "dog"), ("عقیقہ کب کرنا چاہیے", "aqee?q"), ("استخارہ کرنے کا طریقہ", "istikh"), ("هل التدخين حرام", "smok|cigar|tobacco"), ("نظر بد کا علاج", "evil")])
def test_the_english_fatwas_name_what_was_asked_about(client, q, only):
    """The model that compares across languages takes cats for dogs and zakat for the aqiqah."""
    d = ask(client, q)["fatwas"]
    items = (d if d["lang"] == "en" else d["other"])["items"]
    assert items and all(re.search(only, re.sub("[‘’'`ʿ]", "", f["title"]), re.I) for f in items), [f["title"] for f in items]


@need
@pytest.mark.parametrize("q, only", [("keeping a dog in the house", "کت"), ("when should aqiqah be done", "عقیق"), ("evil eye cure", "نظر")])
def test_and_so_do_the_urdu_ones(client, q, only):
    items = ask(client, q)["fatwas"]["other"]["items"]
    assert items and all(only in f["title"] for f in items), [f["title"] for f in items]


@need
def test_the_very_words_of_a_question_do_not_hide_what_others_answered(client):
    d = ask(client, "is it allowed to keep a dog in the house")["fatwas"]
    assert len({f["body"] for f in d["items"]}) >= 4, [f["title"] for f in d["items"]]


@need
@pytest.mark.parametrize("word", ["غیبت", "حسد", "قربانی"])
def test_a_single_word_in_urdu_brings_the_titles_with_it(client, word):
    d = ask(client, word)["fatwas"]
    assert d["lang"] == "ur" or word == "حسد"  # nothing in this one tells it from Arabic
    d = d if d["lang"] == "ur" else d["other"]
    assert d["count"] > 5 and all(word in f["title"] for f in d["items"]), [f["title"] for f in d["items"]]


@need
def test_a_question_in_english_finds_the_urdu_ones_apart(client):
    d = ask(client, "is it allowed to work in a bank")["fatwas"]
    assert d["lang"] == "en" and {f["lang"] for f in d["items"]} == {"en"} and d["other"]["lang"] == "ur"
    assert d["other"]["items"] and all(re.search("بینک|بنک", f["title"]) for f in d["other"]["items"]), [f["title"] for f in d["other"]["items"]]


FOUND = {
    "is music haram": "music|musical", "what breaks the fast": "fast", "is life insurance allowed in islam": "insur", "can i touch the quran without wudu": "quran|qur.an|mus-?haf",
    "can i pray in shoes": "shoe", "does bleeding break wudu": "bleed|blood", "can women visit graves": "grave", "is it haram to have a dog as a pet": "dog|pet", "backbiting": "backbit",
    "can i marry a christian woman": "christian|marry|book", "how to perform istikhara": "istikh", "is smoking haram": "smok|cigar", "are tattoos haram and does my wudu count if i have one": "tattoo",
    "can i combine prayers when travelling": "combin|travel", "my husband doesn't pray and gets angry when i mention it what should i do": "husband|pray", "how to repent from zina": "zina|repent|adulter",
    "i live in a country where the sun barely sets in summer how do i fast and pray isha": "sun|isha|summer|fast|day", "can i give zakat to my brother": "brother|sibling|relativ|sister",
    "is it allowed to take the pill to delay my period for hajj": "pill|period|mens", "what to say before sleeping": "sleep", "is triple talaq in one sitting valid": "talaq|talaaq|divorc",
}


@need
def test_the_first_of_each_body_is_about_the_question(client):
    off = [(q, f["title"]) for q, about in FOUND.items() for f in ask(client, q)["fatwas"]["items"] if not re.search(about, f["title"], re.I)]
    empty = [q for q in FOUND if not ask(client, q)["fatwas"]["items"]]
    assert not empty and len(off) <= 4, off


@need
@pytest.mark.parametrize("q, about", [("ما حكم الموسيقى", "music|song|instrument"), ("هل التدخين حرام", "smok|cigar|tobacco"), ("la musique est-elle interdite", "music|song|instrument"), ("faut-il prier en voyage", "travel|pray"), ("sigara içmek haram mı", "smok|cigar|tobacco")])
def test_questions_in_other_languages_find_them_too(client, q, about):
    d = ask(client, q)["fatwas"]
    assert d["count"] and re.search(about, d["items"][0]["title"], re.I), [f["title"] for f in d["items"]]


@need
def test_a_fatwa_can_be_opened(client):
    d = client.get("/api/fatwa/islamqa/159213").json()
    assert d["title"] == "Are Mortgages Haram?" and d["body_name"] == "Islam Q&A" and d["url"] == "https://islamqa.info/en/answers/159213"
    assert d["paras"][0]["kind"] == "h" and d["question"].startswith("Perhaps my question")
    assert d["like"] and "islamqa" not in {f["body"] for f in d["like"]}, "what others answered comes from other bodies"
    assert {f["lang"] for f in d["like"]} == {"en"}
    for x in ("islamqa/999999999", "nobody/1", "seekers/no-such-answer", "islamqa/%00"):
        assert client.get(f"/api/fatwa/{x}").status_code == 404


@need
def test_a_quotation_is_tied_to_the_narration(client, db):
    body, num = db.execute("SELECT f.body, f.num FROM fx.fatwa f JOIN fx.cites c ON c.fatwa_id=f.id JOIN hadith h ON h.id=c.hadith_id JOIN fx.quote q ON q.id=c.quote_id WHERE h.slug='muslim:1598' AND c.how='number' AND q.words LIKE '%riba%' ORDER BY f.id LIMIT 1").fetchone()
    d = client.get(f"/api/fatwa/{body}/{num}").json()
    n = next(c["n"] for c in d["cited"] if c["slug"] == "muslim:1598")
    marked = " ".join(s["t"] for p in d["paras"] for s in p["segs"] if n in s.get("c", []))
    assert re.search("riba|usury|interest", marked), marked
    assert next(c for c in d["cited"] if c["n"] == n)["grade"] == "Sahih"


@need
def test_a_narration_lists_the_fatwas_that_cite_it(client):
    first = client.get("/api/hadith/muslim:1598").json()["fatwas"]
    more = client.get("/api/hadith/muslim:1598/fatwas", params={"offset": len(first["items"]), "limit": 12}).json()
    assert first["count"] == more["count"] > 60 and len(more["items"]) == 12 and first["other"]["count"] > 300
    urdu = client.get("/api/hadith/muslim:1598/fatwas", params={"lang": "ur", "limit": 12}).json()
    assert urdu["count"] == first["other"]["count"] and {f["lang"] for f in urdu["items"]} == {"ur"}
    seen = [(f["body"], f["num"]) for f in first["items"] + more["items"]]
    assert len(set(seen)) == len(seen)
    assert client.get("/api/hadith/nothing:1/fatwas").json() == {"lang": "en", "count": 0, "items": []}


@need
def test_all_the_fatwas_on_a_question_can_be_paged_through(client):
    n = ask(client, "is music haram")["fatwas"]["count"]
    got = [f for a in range(0, n + 5, 12) for f in client.get("/api/search/fatwas", params={"q": "is music haram", "offset": a, "limit": 12}).json()["items"]]
    assert len(got) == n == len({(f["body"], f["num"]) for f in got})
    only = client.get("/api/search/fatwas", params={"q": "is music haram", "body": "seekers"}).json()
    assert only["count"] < n and {f["body"] for f in only["items"]} == {"seekers"}
    assert {b["id"] for b in client.get("/api/fatwas").json()["bodies"]} == set(fatwas.BODIES)
