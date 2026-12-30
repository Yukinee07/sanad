"""English names for the 49,844 narrators.

The library stores names without vowels, which cannot be romanised safely. But
the same people are named, fully vowelled, millions of times inside the hadith
texts, so the vowels are learned from there: every word takes the vowelling it
most often carries in narrator mentions, and is then romanised by rule. Words
never seen vowelled leave the name marked as incomplete so the site can show
the Arabic alone.

Where a second dataset, matched chain by chain, gives an established English
name for the same person, that name is stored beside it.
"""

from __future__ import annotations

import csv
import json
import re
import sqlite3
from collections import Counter, defaultdict
from pathlib import Path

from app.text import ar_norm

ROOT = Path(__file__).resolve().parent.parent
RAW, BUILD = ROOT / "data" / "raw", ROOT / "data" / "build"

FATHA, DAMMA, KASRA, SUKUN, SHADDA = "\u064e", "\u064f", "\u0650", "\u0652", "\u0651"
TANWIN = {"\u064b", "\u064c", "\u064d"}
DAGGER = "\u0670"
VOWEL = {FATHA: "a", DAMMA: "u", KASRA: "i"}
MARKS = set(VOWEL) | TANWIN | {SUKUN, SHADDA, DAGGER}
LETTER = {
    "ب": "b", "ت": "t", "ث": "th", "ج": "j", "ح": "h", "خ": "kh", "د": "d", "ذ": "dh", "ر": "r", "ز": "z",
    "س": "s", "ش": "sh", "ص": "s", "ض": "d", "ط": "t", "ظ": "z", "ع": "'", "غ": "gh", "ف": "f", "ق": "q",
    "ك": "k", "ل": "l", "م": "m", "ن": "n", "ه": "h", "ء": "'", "أ": "'", "إ": "'", "ؤ": "'", "ئ": "'",
}
SUN = set("تثدذرزسشصضطظلن")

# Spellings an English reader already knows, and words the vowels cannot settle.
FIXED = {
    "الله": "Allah", "عبد": "'Abd", "بن": "ibn", "ابن": "ibn", "بنت": "bint", "ابنه": "daughter of", "ابو": "Abu", "ابي": "Abi", "ام": "Umm",
    "محمد": "Muhammad", "احمد": "Ahmad", "علي": "'Ali", "عمر": "'Umar", "عثمان": "'Uthman", "عائشه": "'A'isha", "فاطمه": "Fatima",
    "الرحمن": "al-Rahman", "النبي": "the Prophet", "رسول": "the Messenger", "مولي": "freedman of", "عمرو": "'Amr", "ذر": "Dharr", "زوج": "wife of", "موسي": "Musa", "عيسي": "'Isa", "يحيي": "Yahya",
    "مصطفي": "Mustafa", "ليلي": "Layla", "سلمي": "Salma", "بشري": "Bushra", "الزهري": "al-Zuhri", "هريره": "Hurayra", "اسحاق": "Ishaq", "اسماعيل": "Isma'il",
    "ابراهيم": "Ibrahim", "داود": "Dawud", "سليمان": "Sulayman", "سفيان": "Sufyan", "شعبه": "Shu'ba", "معاويه": "Mu'awiya", "الاعمش": "al-A'mash",
    "انس": "Anas", "مالك": "Malik", "عباس": "'Abbas", "العباس": "al-'Abbas", "مسعود": "Mas'ud", "سعيد": "Sa'id", "سعد": "Sa'd", "زيد": "Zayd", "حسن": "Hasan", "الحسن": "al-Hasan",
    "الحسين": "al-Husayn", "حسين": "Husayn", "جعفر": "Ja'far", "ابيه": "his father", "جده": "his grandfather",
    "القرشي": "al-Qurashi", "الانصاري": "al-Ansari", "العدوي": "al-'Adawi", "التيمي": "al-Taymi", "التميمي": "al-Tamimi", "الاسدي": "al-Asadi", "الهاشمي": "al-Hashimi",
    "البخاري": "al-Bukhari", "النيسابوري": "al-Naysaburi", "الترمذي": "al-Tirmidhi", "النسائي": "al-Nasa'i", "النسايي": "al-Nasa'i", "القزويني": "al-Qazwini", "السجستاني": "al-Sijistani",
    "الدارمي": "al-Darimi", "الشيباني": "al-Shaybani", "الازدي": "al-Azdi", "العتكي": "al-'Ataki", "الثقفي": "al-Thaqafi", "الكوفي": "al-Kufi", "البصري": "al-Basri", "المدني": "al-Madani",
    "ماجه": "Majah", "ماجة": "Majah", "شيبه": "Shayba", "جريج": "Jurayj", "عيينه": "'Uyayna", "الثوري": "al-Thawri", "خديجه": "Khadija", "حفصه": "Hafsa", "طلحه": "Talha", "حمزه": "Hamza",
}


# Companions best known by another name than the one the library files them under.
# The Arabic record is repeated here and checked, so a wrong number cannot slip in.
KNOWN = {
    4396: ("أبو هريرة الدوسي", "Abu Hurayra"), 4049: ("عائشة بنت أبي بكر الصديق", "'A'isha bint Abi Bakr"), 4883: ("عبد الله بن العباس القرشي", "'Abd Allah ibn 'Abbas"),
    3260: ("أبو سعيد الخدري", "Abu Sa'id al-Khudri"), 4980: ("عبد الله بن عمرو السهمي", "'Abd Allah ibn 'Amr ibn al-'As"), 5021: ("عبد الله بن قيس الأشعري", "Abu Musa al-Ash'ari"),
    8101: ("أم سلمة زوج النبي", "Umm Salama"), 2187: ("أبو ذر الغفاري", "Abu Dharr al-Ghifari"), 1190: ("الحارث بن ربعي السلمي", "Abu Qatada al-Ansari"),
    5680: ("أبو مسعود الأنصاري", "Abu Mas'ud al-Ansari"), 7929: ("نفيع بن مسروح الثقفي", "Abu Bakra al-Thaqafi"), 396: ("أبي بن كعب الأنصاري", "Ubayy ibn Ka'b"),
    6271: ("عويمر بن مالك الأنصاري", "Abu al-Darda'"), 3929: ("صدي بن عجلان الباهلي", "Abu Umama al-Bahili"), 2055: ("ثوبان بن بجدد القرشي", "Thawban"),
    2955: ("رملة بنت أبي سفيان الأموية", "Umm Habiba bint Abi Sufyan"), 4374: ("عبد الرحمن بن سعد الساعدي", "Abu Humayd al-Sa'idi"), 8175: ("وهب بن وهب السوائي", "Abu Juhayfa"),
    8543: ("يعلى بن منية التميمي", "Ya'la ibn Umayya"), 6382: ("فاختة بنت أبي طالب الهاشمية", "Umm Hani' bint Abi Talib"), 2698: ("خباب بن الأرت التميمي", "Khabbab ibn al-Aratt"),
    7908: ("نضلة بن عمرو الأسلمي", "Abu Barza al-Aslami"), 5038: ("عبد الله بن مالك بن بحينة", "'Abd Allah ibn Buhayna"), 6630: ("لبابة بنت الحارث الهلالية", "Umm al-Fadl bint al-Harith"),
    6674: ("مالك بن ربيعة الساعدي", "Abu Usayd al-Sa'idi"), 2756: ("خويلد بن شريح الخزاعي", "Abu Shurayh al-Khuza'i"), 1420: ("الربيع بنت معوذ الأنصارية", "Al-Rubayyi' bint Mu'awwidh"),
    7: ("آمنة بنت محصن الأسدية", "Umm Qays bint Mihsan"), 6257: ("حارث بن عوف الليثي", "Abu Waqid al-Laythi"), 1686: ("المقدام بن معدي كرب الكندي", "Al-Miqdam ibn Ma'dikarib"),
    2113: ("أبو ثعلبة الخشني", "Abu Tha'laba al-Khushani"), 7863: ("نافع مولى ابن عمر", "Nafi', freedman of Ibn 'Umar"),
    2323: ("حذيفة بن أسيد الغفاري", "Hudhayfa ibn Asid al-Ghifari"), 6388: ("فاطمة بنت رسول الله", "Fatima, daughter of the Prophet"), 3953: ("صفية بنت حيي النضيرية", "Safiyya bint Huyayy"),
    3165: ("زينب بنت أم سلمة المخزومية", "Zaynab bint Umm Salama"), 3448: ("سفينة مولى النبي", "Safina, freedman of the Prophet"), 8092: ("يزيد بن قنافة الطائي", "Hulb al-Ta'i"),
    686: ("أم هشام بنت حارثة النجارية", "Umm Hisham bint Haritha"), 1539: ("الفارعة بنت مالك الخدرية", "Al-Fari'a bint Malik al-Khudriyya"), 2115: ("جرهد بن رزاح الأسلمي", "Jarhad al-Aslami"),
    1066: ("أبو السمح مولى النبي", "Abu al-Samh, freedman of the Prophet"), 3533: ("سلمى مولاة النبي", "Salma, freedwoman of the Prophet"),
    7827: ("ميمونة بنت سعد خادم النبي", "Maymuna bint Sa'd, servant of the Prophet"), 262: ("عبيد مولى النبي صلى الله عليه وسلم", "'Ubayd, freedman of the Prophet"),
    357: ("أبو مويهبة مولى رسول الله صلى الله عليه وسلم", "Abu Muwayhiba, freedman of the Prophet"),
}

# Read through the 420 most frequent narrators, and everyone the vowels left without a
# name: these came out wrong or not at all. Same check on the Arabic.
CORRECTED = {
    1003: ("إسماعيل بن علية الأسدي", "Isma'il ibn 'Ulayya al-Asadi"), 2880: ("ربعي بن علية الأسدي", "Rib'i ibn 'Ulayya al-Asadi"), 6171: ("عمرو بن علي الفلاس", "'Amr ibn 'Ali al-Fallas"),
    5688: ("عقيل بن خالد الأيلي", "'Uqayl ibn Khalid al-Ayli"), 3457: ("سلام بن سليم الحنفي", "Sallam ibn Sulaym al-Hanafi"), 7633: ("معمر بن أبي عمرو الأزدي", "Ma'mar ibn Rashid al-Azdi"),
    5703: ("عكرمة مولى ابن عباس", "'Ikrima, freedman of Ibn 'Abbas"), 7842: ("نافذ مولى ابن عباس", "Nafidh, freedman of Ibn 'Abbas"), 3483: ("سلمان مولى عزة", "Salman, freedman of 'Azza"),
    6225: ("عمير مولى ابن مسعود", "'Umayr, freedman of Ibn Mas'ud"), 7785: ("مولى ابن سباع", "A freedman of Ibn Siba'"), 7797: ("مولى ابن الأسقع", "A freedman of Ibn al-Asqa'"),
    5957: ("عمر بن سفينة مولى النبي", "'Umar ibn Safina"), 8501: ("يسار بن زيد مولى النبي", "Yasar ibn Zayd, freedman of the Prophet"), 3648: ("سمي القرشي", "Sumayy al-Qurashi"),
    2996: ("زر بن حبيش الأسدي", "Zirr ibn Hubaysh al-Asadi"), 8527: ("يعقوب بن عبد الرحمن القاري", "Ya'qub ibn 'Abd al-Rahman al-Qari"), 8549: ("يعلى بن عبيد الطناقسي", "Ya'la ibn 'Ubayd al-Tanafisi"),
    5739: ("علي زين العابدين", "'Ali ibn al-Husayn Zayn al-'Abidin"), 8015: ("هجيمة بنت حيي الأوصابية", "Umm al-Darda' the Younger"), 3770: ("شراحيل بن آده الصنعاني", "Sharahil ibn Ada al-San'ani"),
    6907: ("محمد بن جعفرالأسدي", "Muhammad ibn Ja'far al-Asadi"), 8413: ("يزيد بن خميرالرحبي", "Yazid ibn Khumayr al-Rahabi"), 4417: ("عبد الرحمن بن عبد الله القس", "'Abd al-Rahman ibn 'Abd Allah al-Qass"),
    # a Successor whom the library labels with the name of the Companion Ibn al-Mughaffal (5105)
    5102: ("عبد الله بن المغفل المزني", "'Abd Allah ibn Ma'qil ibn Muqarrin al-Muzani"),
    7387: ("مرجانة المدنية", "Marjana al-Madaniyya"), 8580: ("يوسف بن عبد الله الإسرائيلي", "Yusuf ibn 'Abd Allah ibn Salam"), 3242: ("سعد بن حفص الضخم", "Sa'd ibn Hafs al-Dakhm"),
    4233: ("عبد الحميد بن كرديد البصري", "'Abd al-Hamid ibn Kurdid al-Basri"), 6298: ("عيسى بن إبراهيم المثرودي", "'Isa ibn Ibrahim al-Mathrudi"), 7653: ("مقاتل بن حيان النبطي", "Muqatil ibn Hayyan al-Nabati"),
    6385: ("فاطمة بنت الحسين الهاشمية", "Fatima bint al-Husayn"), 3508: ("سلمة بن صهيبة الهمداني", "Salama ibn Suhayba al-Hamdani"), 1172: ("الجلاح بن عبد الله لأموي", "Al-Julah ibn 'Abd Allah al-Umawi"),
    7728: ("موسى بن جعفر الكاظم", "Musa ibn Ja'far al-Kazim"), 127: ("أبو بكر بن عمارة بن روبية", "Abu Bakr ibn 'Umara ibn Ruwayba"), 4424: ("جردقة البصري", "Jardaqa al-Basri"),
}


def split_marks(w: str):
    out, i = [], 0
    while i < len(w):
        c, i, m = w[i], i + 1, ""
        while i < len(w) and w[i] in MARKS:
            m, i = m + w[i], i + 1
        out.append((c, m))
    return out


def romanise(w: str) -> str:
    """A vowelled word, case ending dropped, in plain readable letters."""
    u = split_marks(w)
    art = ""
    if len(u) > 3 and u[0][0] in "اٱ" and u[1][0] == "ل":
        art, u = "al-", u[2:]
        if u and SHADDA in u[0][1] and u[0][0] in SUN:
            u[0] = (u[0][0], u[0][1].replace(SHADDA, ""))
    out = ""
    for k, (c, m) in enumerate(u):
        last = k == len(u) - 1
        v = next((VOWEL[x] for x in m if x in VOWEL), "")
        prev = out[-1:] if out else ""
        if c in "اٱ" or c == "آ":
            if k == 0:
                out += v or ("a" if c == "آ" else "")
            elif prev != "a":
                out += "a"
            continue
        if c == "ى":
            out += "" if prev == "a" else "a"
            continue
        if c == "ة":
            out += "" if prev == "a" else "a"
            continue
        if c in "وي":
            glide = "w" if c == "و" else "y"
            if not v and SHADDA not in m and prev == ("u" if c == "و" else "i"):
                continue  # a long vowel, already written
            if last and c == "ي" and prev == "i":
                continue  # the nisba ending: al-Qurashiyy -> al-Qurashi
            out += glide * (2 if SHADDA in m and not last else 1)
        elif k == 0 and c in "أإ":
            out += ""
        else:
            x = LETTER.get(c, "")
            out += x + (x if SHADDA in m and not last else "")
        if v and not last:
            out += v
        if DAGGER in m and not out.endswith("a"):
            out += "a"
    out = out.strip("'") if out.startswith("''") else out
    i = 1 if out.startswith("'") else 0
    return art + out[:i] + out[i : i + 1].upper() + out[i + 1 :]


CASE = MARKS - {SHADDA, DAGGER}


def learn(con) -> dict[str, tuple[str, int, float]]:
    """bare word -> (its usual vowelling without the case ending, times seen, share)."""
    seen: dict[str, Counter] = defaultdict(Counter)
    q = "SELECT substr(h.nass, r.start + 1, r.end - r.start) FROM hadith_rawis r JOIN hadiths h ON h.id = r.hadith_id WHERE h.id % 3 = 0"
    for (t,) in con.execute(q):
        for w in t.split():
            if FATHA not in w and DAMMA not in w and KASRA not in w and SUKUN not in w:
                continue
            w = re.sub("[^\u0621-\u0652\u0670\u0671]", "", w)
            b = ar_norm(w)
            if not b:
                continue
            u = split_marks(w)
            c, m = u[-1]
            u[-1] = (c, "".join(x for x in m if x not in CASE))
            seen[b]["".join(c + m for c, m in u)] += 1
    out = {}
    for b, c in seen.items():
        (v, n), tot = c.most_common(1)[0], sum(c.values())
        out[b] = (v, tot, n / tot)
    return out


def main() -> None:
    con = sqlite3.connect(f"file:{(RAW / 'hadith-kg' / 'hadith-kg.db').as_posix()}?mode=ro", uri=True)
    lex = learn(con)
    print("words with learned vowels:", len(lex))
    established = {}
    with open(RAW / "rawis" / "kaggle_rawis.csv", encoding="utf-8", newline="") as f:
        for r in csv.DictReader(f):
            en = re.split(r"[\u0600-\u06ff]", r["name"])[0].strip(" (/-\u200e")
            established[int(r["scholar_indx"])] = (re.sub(r"\s+", " ", en), r["name"])
    votes = json.loads((BUILD / "rawi_votes.json").read_text())
    rows, complete, matched, unknown = [], 0, 0, Counter()
    companions = defaultdict(list)
    for rid, nick, name, rank_no, qty in con.execute("SELECT id, nickname, name, rank_no, riwaya_qty FROM rawis"):
        words, ok = [], True
        full = re.sub(r"\s*صل[ىي] الله عليه وسلم", "", nick or name)
        bare = [ar_norm(w) for w in full.split()]
        for k, w in enumerate(full.split()):
            b = bare[k]
            if b == "ابي" and k == 0 and bare[1:2] == ["بن"]:
                words.append("Ubayy")
            elif b == "عليه" and w.endswith("ة"):
                words.append("'Ulayya")
            elif b in FIXED:
                words.append(FIXED[b])
            elif b in lex:
                words.append(romanise(lex[b][0]))
            elif b:
                ok = False
                unknown[b] += 1
                words.append(w)
        en = re.sub(r"\s+", " ", " ".join(x for x in words if x)).strip()
        en = en[:1].upper() + en[1:] if en[:1] != "'" else en
        alt = None
        v = votes.get(str(rid))
        if v:
            (kid, n), tot = v[0], sum(x[1] for x in v)
            if n >= 2 and n / tot >= 0.8 and kid in established:
                k_en, k_full = established[kid]
                a, b = set(ar_norm(name + " " + nick).split()), set(ar_norm(k_full).split())
                if k_en and len((a & b) - {"بن", "ابو", "ابي", "ابن", "عبد", "الله"}) >= 1:
                    alt, matched = k_en, matched + 1
        complete += ok
        rows.append((rid, en if ok else None, alt))
        if ok and rank_no == 1:
            m = re.match(r"(.+ (?:ibn|bint) .+) al-\S+(?:i|iyya)$", en)
            companions[m.group(1) if m else en].append((qty, rid))
    # Companions are known without their tribal name, unless that is what tells two apart.
    short = {}
    for nm, people in companions.items():
        people.sort(reverse=True)
        if len(people) == 1 or people[0][0] >= 20 * max(1, people[1][0]):
            short[people[0][1]] = nm
    nick = dict(con.execute("SELECT id, nickname FROM rawis"))
    for rid, (ar, en) in {**KNOWN, **CORRECTED}.items():
        assert nick[rid].strip() == ar, (rid, nick[rid], ar)
        short[rid] = en
    rows = [(rid, en, alt, short.get(rid)) for rid, en, alt in rows]
    out = sqlite3.connect(BUILD / "names.db")
    out.executescript("DROP TABLE IF EXISTS names; CREATE TABLE names(id INTEGER PRIMARY KEY, en TEXT, alt TEXT, short TEXT)")
    out.executemany("INSERT INTO names VALUES(?,?,?,?)", rows)
    out.commit()
    print(f"narrators {len(rows)}, romanised completely {complete} ({complete/len(rows):.1%}), established English name matched {matched}")
    print("most common words without vowels:", unknown.most_common(25))
    for (a, b, c, n) in out.execute("SELECT id, en, alt, short FROM names WHERE id IN (3443,5913,5719,6796,8272,4698,6817,4396,1131,8160,3436,7185,5722,5551,4967,7863,6659,4049,2484,5049,6852)"):
        print("  ", a, con.execute("SELECT nickname FROM rawis WHERE id=?", (a,)).fetchone()[0], "->", b, "| established:", c, "| short:", n)


if __name__ == "__main__":
    main()
