"""The text functions everything else stands on."""

import pytest

from app import glossary, known
from app.answer import _around, closest_is_weak, spans
from app.detail import tree
from app.same import fold, same
from app.text import (
    ar_bare, ar_compare_tokens, ar_norm, ar_query_terms, attribution, chain_note, clean_question, en_index_text, is_arabic, locate, narration_end, passages, split_note, teller,
)


def test_spelling_differences_between_editions_disappear():
    a = "حَدَّثَنَا أَبُو بَكْرٍ، عَنْ عَائِشَةَ ـ رضى الله عنها ـ قَالَتْ: قَالَ رَسُولُ اللَّهِ صلى الله عليه وسلم"
    b = "حدثنا ابو بكر عن عائشة رضي الله عنها قالت قال رسول الله ﷺ"
    assert ar_compare_tokens(a) == ar_compare_tokens(b)


def test_vowels_are_removed_but_letters_are_not():
    assert ar_bare("إِنَّمَا الأَعْمَالُ بِالنِّيَّاتِ") == "إنما الأعمال بالنيات"
    assert ar_norm("إِنَّمَا الأَعْمَالُ") == "انما الاعمال"


@pytest.mark.parametrize("s,yes", [("ما حكم الصلاة", True), ("prayer", False), ("prayer صلاة", False), ("123", False), ("", False)])
def test_language(s, yes):
    assert is_arabic(s) is yes


def test_arabic_question_words_are_not_searched_for():
    assert ar_query_terms("ما هي أحكام الصيام في رمضان") == ar_query_terms("احكام الصيام رمضان")


def test_transliteration_marks_do_not_matter():
    assert en_index_text("Jumu'ah") == en_index_text("Jumuʿah") == en_index_text("jumu`ah") == "jumuah"


@pytest.mark.parametrize("word,other", [("namaz", "prayer"), ("wudhu", "ablution"), ("roza", "fasting"), ("riba", "usury"), ("janaza", "funeral"), ("dua", "supplication")])
def test_other_words_for_the_same_thing(word, other):
    assert f'"{other}"' in glossary.fts_query(word) and other in glossary.gloss(word)


def test_a_question_of_only_small_words_is_not_a_word_search():
    assert glossary.fts_query("what is it") is None


LONG = " ".join(f"Sentence number {i} says something of its own." for i in range(120))


def test_long_narrations_are_cut_without_losing_anything():
    ps = passages(LONG)
    assert len(ps) > 2 and all(len(p.split()) <= 260 for p in ps)
    for i in range(120):
        assert any(f"number {i} says" in p for p in ps)
    assert all(LONG[locate(LONG, p) :].startswith(p[:40]) for p in ps)
    assert passages("Short text.") == ["Short text."]


def test_sentences():
    t = 'Abdullah b. Umar said: "Islam is built on five." He listed them (i. e. the pillars). Someone asked: "And then?" He said no more.'
    assert [t[a:b] for a, b in spans(t)][0] == 'Abdullah b. Umar said: "Islam is built on five."'
    assert "".join(t[a:b] for a, b in spans(t)).replace(" ", "") == t.replace(" ", "")


def test_an_excerpt_brings_the_reply_with_it():
    t = ("People said a thing that is not so. " * 3) + 'They claim the prayer is void. I said, "That is wrong, I saw the Prophet do otherwise." ' + ("More was said later that day. " * 30)
    at = t.index("They claim")
    a, b = _around(t, at, at + len("They claim the prayer is void."))
    assert "That is wrong" in t[a:b]


def test_whose_words():
    assert attribution(1, "قال رسول الله صلى الله عليه وسلم الدين النصيحة") == 1
    assert attribution(2, "أن رسول الله صلى الله عليه وسلم أعتق صفية") is None  # labelled as a Companion's, but it is not
    assert attribution(2, "قال ابن عمر إذا كانوا أربعة فلا بأس") == 2
    assert attribution(1, "قال ابن عمر إذا كانوا أربعة فلا بأس") is None
    assert attribution(1, "وحدثناه ابن المثنى حدثنا شعبة بهذا الإسناد مثله") == 1


def test_people_who_narrated_from_each_other_do_not_make_a_circle():
    t = tree([[-1, 5913, 3443, 8272], [-1, 5913, 8272, 3443]])
    depth = {n["id"]: n["depth"] for n in t["nodes"]}
    assert all(depth[e["from"]] < depth[e["to"]] for e in t["edges"])
    assert sorted(n["rawi"] for n in t["nodes"]).count(3443) == 2


@pytest.mark.parametrize(
    "text,yes",
    [
        ("This hadith has been narrated by Zuhri with the same chain of transmitters.", True),
        ("The tradition mentioned above has also been transmitted by Humaid b. Hilal with a different chain of transmitters and to the same effect.", True),
        ("(Another chain with similar narration)", True),
        ("As above.", True),
        ("See translation for hadith 484 above", True),
        ("I said to Anas like (that mentioned above).", True),
        ("Similar to the previous chain and said: \"Between a slave and Shirk or disbelief is abandoning the Salat.\"", False),
        ("The conduct of the Prophet (ﷺ) was entirely according to the Qur'an. [Muslim in a long Hadith] .", False),
        ("When any one of you invites his brother, he (the latter) should accept his wedding feast, or any other like it.", False),
        ("The Messenger of Allah (ﷺ) said: Actions are but by intentions.", False),
        ("The Prophet was asked about seawater, and he said: \"Its water is a means of purification.\"  Another chain with similar wording.", False),
        ("Anas said the conquest of Constantinople would be associated with the coming of the last hour. Tirmidhi transmitted it, saying this is a gharib tradition.", False),
    ],
)
def test_entries_that_only_record_another_chain(text, yes):
    assert chain_note(text) is yes


@pytest.mark.parametrize(
    "narration,remark",
    [
        ('Yahya related to me from Malik that Umar divorced her when she was purified."', '\n\nMalik said, "This is the best of what I have heard about it."'),
        ("The Prophet (ﷺ) said: That is only a part of his body.", "\n\nAbu Dawud said: The tradition has been transmitted by others."),
        ('He said: "I saw them wearing them in the winter."', "\n\n[Abu 'Eisa said:] This Hadith is Hasan Sahih"),
        ('He said: "The gates of the fire are closed and the devils are chained up."', " Abu 'Abdur-Rahman said: this narration is a mistake."),
        ("Allah's Messenger spent one whole night reciting a verse from the Qur'an.", "\n\nCommentary: The verse is the last one of its surah."),
    ],
)
def test_a_compilers_remark_is_not_part_of_the_narration(narration, remark):
    assert (narration + remark)[: narration_end(narration + remark)].rstrip() == narration


def test_an_entry_that_opens_with_malik_is_itself_the_report():
    t = "Malik said that he had heard that Said ibn al-Musayyab used to say, \"There is no harm in that.\""
    assert narration_end(t) == len(t)


@pytest.mark.parametrize(
    "asked,hint", [("my dad is ill", "father"), ("he is broke and owes me", "insolvent"), ("is it ok to be mad at him for a week", "forsake"), ("does islam allow photos", "picture")]
)
def test_everyday_words_lead_to_the_words_of_the_narrations(asked, hint):
    assert hint in glossary.gloss(asked) and f'"{hint}"' in glossary.fts_query(asked)


def test_a_word_with_two_meanings_is_left_alone():
    assert "insolvent" not in glossary.gloss("i broke my fast by accident")
    assert "forsake" not in glossary.gloss("cut off the hand of the thief")


def test_misspelt_terms_are_understood():
    rare = {"wuddhu": 0, "tahajud": 0, "vape": 0}
    assert '"ablution"' in glossary.fts_query("how to make wuddhu", lambda w: rare.get(w, 60))
    assert '"tahajjud"' in glossary.fts_query("is tahajud a must", lambda w: rare.get(w, 60))
    assert glossary.corrected("vape") is None


@pytest.mark.parametrize("typed,read", [("zina ki saza", "zina punishment"), ("maa baap ke huqooq", "mother father rights"), ("what is the sin of lying", None), ("women in the mosque", None)])
def test_urdu_in_latin_letters(typed, read):
    assert glossary.from_urdu(typed) == read


def test_a_chain_only_entry_stands_behind_its_narration():
    words = {1: frozenset("abcdef"), 2: frozenset("abcdef"), 3: frozenset("uvwxyz")}
    lines = fold([(0.9, 2), (0.8, 1), (0.7, 3)], lambda i: 5, words.get, lambda i: True, lambda i: i == 2)
    assert [[i for _, i in m] for m in lines] == [[1, 2], [3]]
    assert fold([(0.9, 2)], lambda i: 5, words.get, lambda i: True, lambda i: True) == []


# --- what is typed or pasted ----------------------------------------------------


def test_a_pasted_text_becomes_one_plain_line():
    assert clean_question("  what\x00 is\n\n zakat\t?  ") == "what is zakat ?"
    assert clean_question("إِنَّمَا الأَعْمَالُ بِالنِّيَّاتِ") == "إنما الأعمال بالنيات"  # a pasted narration has as many signs as letters
    cut = clean_question("word " * 500)
    assert len(cut) <= 400 and cut.endswith("word")


def test_the_translators_footnotes_are_kept_apart():
    text, note = split_note("He touched the corner with a stick.[1]\n[1] The corner of the Ka'bah in which the Black Stone is set.")
    assert text == "He touched the corner with a stick.[1]" and note.startswith("[1] The corner")
    text, note = split_note("The Prophet said: Do not do that. (Note: this refers to an old custom.)")
    assert text == "The Prophet said: Do not do that." and "old custom" in note
    assert split_note("The Prophet said: Take note of this and act.") == ("The Prophet said: Take note of this and act.", None)


@pytest.mark.parametrize(
    "narrator,en,who",
    [
        ("Narrated Jabir b. 'Abd Allah :", "", "Jabir b. 'Abd Allah"), ("'A'isha reported:", "", "A'isha"), ("Abu Huraira:", "He said: ...", "Abu Huraira"), ("It was narrated that:", "", None),
        ("Narrated Abu Huraira:", "", "Abu Huraira"), ("It was narrated from 'Aishah that:", "", "Aishah"), ("", "It was narrated that Jabir bin 'Abdullah said: ...", "Jabir bin 'Abdullah"),
        ("", "On the authority of Abu Dharr, who said: ...", "Abu Dharr"), ("", "The Messenger of Allah said: ...", None), ("", "He said: I saw him.", None),
    ],
)
def test_who_the_english_names_as_the_teller(narrator, en, who):
    assert teller(narrator, en) == who


def test_a_mans_name_is_not_a_remark_by_malik():
    t = "It was narrated that one of the companions went out and met Ka'b b. Malik said: I stayed behind from the battle and regretted it."
    assert narration_end(t) == len(t)


# --- one narration or two ---------------------------------------------------------


def test_the_same_companion_makes_the_difference():
    """Retold by one Companion, a narration keeps a good part of its words. Two
    Companions on one subject share as many without it being one narration."""
    a, b = frozenset("abcdefgh"), frozenset("abcdwxyz")
    assert same(a, b, teller=True) and not same(a, b, teller=False)
    assert same(a, frozenset("abcdefgz"), teller=False)
    assert not same(frozenset("ab"), frozenset("ax"), teller=True)


# --- what is quoted ----------------------------------------------------------------

TALE = " ".join(f"On day {i} they travelled on to the next well and rested there until it was cool." for i in range(40))


def test_an_excerpt_never_begins_with_words_that_lean_on_what_came_before():
    t = TALE + ' A man asked: "Is it allowed?" He said, "Yes, do so." ' + TALE
    at = t.index('He said, "Yes')
    a, b = _around(t, at, at + 22)
    assert "Is it allowed" in t[a:b] and len(t[a:b].split()) <= 150
    assert not t[a:b].startswith(("He said", '"Yes'))


def test_a_weak_narration_that_comes_closest_is_named_as_such():
    weak, sound = {"id": 1, "p": 0.9, "tier": 4}, {"id": 2, "p": 0.6, "tier": 1}
    assert closest_is_weak([sound, weak]) is weak
    assert closest_is_weak([{**sound, "p": 0.85}, weak]) is None  # an accepted one answers as well
    assert closest_is_weak([{**sound, "direct": True}, weak]) is None  # and so does the one that was named
    assert closest_is_weak([{**weak, "p": 0.5}]) is None and closest_is_weak([]) is None


# --- well-known sayings -------------------------------------------------------------


@pytest.mark.parametrize(
    "asked,slug",
    [("tie your camel", "tirmidhi:2517"), ("actions are judged by intentions", "bukhari:1"), ("who is my mawla ali", "tirmidhi:3713"), ("is music haram", "bukhari:5590"), ("can i keep a dog in the house", "bukhari:5480")],
)
def test_a_saying_known_by_a_few_words(asked, slug):
    assert slug in known.narrations_known_as(asked, False)[0]


@pytest.mark.parametrize("asked", ["prayer", "how do i repair my car", "can a woman lead the prayer", "a dog licked my plate", "what is the capital of australia"])
def test_other_questions_are_not_taken_for_a_saying(asked):
    assert known.narrations_known_as(asked, False)[0] == []


def test_arabic_sayings():
    assert known.narrations_known_as("اعقلها وتوكل", True)[0] == ["tirmidhi:2517"]
    assert known.narrations_known_as("كيف أصلح سيارتي", True)[0] == []


def test_urdu_is_told_from_arabic_and_persian():
    from app.text import is_urdu, ur_index_text

    assert all(map(is_urdu, ("کیا بینک میں نوکری کرنا جائز ہے", "غیبت", "قربانی", "بیوی"))) and not any(map(is_urdu, ("ما حكم الموسيقى", "حسد", "حکم موسیقی چیست", "is it allowed", "")))
    assert ur_index_text("زکوٰۃ") == ur_index_text("زكوة") and ur_index_text("نظرِ بد کا علاج") == "نظر بد كا علاج"
    assert ur_index_text("پکانا") != ur_index_text("گانا") and all(" " not in ur_index_text(w) for w in ("داڑھی", "کپڑے", "پردہ", "چاند", "ٹخنے"))
