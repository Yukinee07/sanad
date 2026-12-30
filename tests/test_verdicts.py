"""The authenticity grouping rests on these readings, so each is pinned."""

import pytest

from app.verdicts import classify_ar, classify_en, classify_ruling, combine, in_english

AR = [
    ("إسناده صحيح", "sahih"),
    ("إسناده صحيح على شرط الشيخين", "sahih"),
    ("على شرط البخاري ومسلم", "sahih"),
    ("صحيح: ق.", "sahih"),
    ("إسناده صحيح والحديث متفق عليه", "sahih"),
    ("صحيح لغيره وهذا إسناد ضعيف", "sahih"),
    ("حديث صحيح وهذا إسناد ضعيف", "sahih"),
    ("إسناده ضعيف ولكن الحديث صحيح", "sahih"),
    ("إسناده ضعيف غير أن الحديث صحيح", "sahih"),
    ("إسناده ضعيف ولكن الحديث متفق عليه", "sahih"),
    ("إسناده حسن والحديث صحيح", "sahih"),
    ("لم يتكلم عليه المؤلف وهو صحيح", "sahih"),
    ("حسن صحيح", "hasan_sahih"),
    ("حسن صحيح - «الصحيحة» (439).", "hasan_sahih"),
    ("حسن - «صحيح أبي داود» (1940).", "hasan"),  # cites a book called Sahih Abi Dawud
    ("ضعيف - «صحيح أبي داود» (12).", "daif"),
    ("حسن لغيره وهذا إسناد ضعيف", "hasan"),
    ("إسناده جيد", "hasan"),
    ("إسناده قوي", "hasan"),
    ("إسناده محتمل للتحسين", "hasan"),
    ("إسناده ضعيف", "daif"),
    ("إسناده ضعيف لضعف ليث بن أبي سليم", "daif"),
    ("إسناده ضعيف لإبهام الرجل وبقية رجاله ثقات رجال الصحيح", "daif"),
    ("ضعيف الإسناد موقوفا", "daif"),
    ("فيه انقطاع", "daif"),
    ("بل منكر", "daif"),
    ("لم يصح", "daif"),
    ("إسناده مسلسل بالضعفاء", "daif"),
    ("رجاله ثقات غير أنه منقطع", "daif"),
    ("إسناده ضعيف جدا", "daif_jiddan"),
    ("إسناده واه", "daif_jiddan"),
    ("حسين متروك", "daif_jiddan"),
    ("بل موضوع", "mawdu"),
    ("أظنه موضوعا", "mawdu"),
    ("رجاله ثقات والحديث صحيح", "sahih"),
    ("رجاله ثقات", None),
    ("رجاله رجال الصحيح", None),
    ("رجاله ثقات رجال الشيخين غير سماك فمن رجال مسلم وهو صدوق حسن الحديث", None),
    ("سكت عنه الذهبي في التلخيص", None),
    ("لم يحكم عليه المحقق", None),
    ("مكرر ما قبله", None),
    ("", None),
]
EN = [
    ("Sahih", "sahih"), ("Isnaad Sahih", "sahih"), ("Sahih - Agreed Upon", "sahih"), ("Sahih Muslim", "sahih"),
    ("Sahih Lighairihi", "sahih"), ("Sahih hadeeth and its isnad is Hasan", "sahih"),
    ("Hasan Sahih", "hasan_sahih"), ("Hasan", "hasan"), ("Qawi", "hasan"),
    ("Hasan because of corroborating evidence; this is a Da'if isnad", "hasan"),
    ("Sanad Da'if wal-Hadīth Hasan", "hasan"),
    ("Daif", "daif"), ("Da’if", "daif"), ("Isnād Da'īf", "daif"), ("Shadh", "daif"), ("Munkar", "daif"),
    ("Da if", "daif"), ("Da,if", "daif"), ("Da'if [jiddan (very weak)]", "daif_jiddan"),
    ("Very Daif", "daif_jiddan"), ("Da'if Jiddan", "daif_jiddan"), ("Maudu’", "mawdu"), ("Batil", "mawdu"),
    ("Sahih lighairihi. This isnad is weak because it is interrupted", "sahih"), ("Munkar Daif", "daif"), ("Mauquf Daif", "daif"),
    ("Mauquf", None), ("-", None), ("1: Sahih 2: 3: Sahih Mauquf 4: The chain is da'if", None),
]


@pytest.mark.parametrize("text,cls", AR)
def test_arabic(text, cls):
    assert classify_ar(text) == cls


@pytest.mark.parametrize("text,cls", EN)
def test_english(text, cls):
    assert classify_en(text) == cls


def test_combining_scholars():
    assert combine(["sahih", "sahih"]) == (1, "sahih", True)
    assert combine(["sahih", "hasan"]) == (2, "hasan", False)  # a tie takes the lower degree
    assert combine(["sahih", "sahih", "hasan"]) == (1, "sahih", False)
    assert combine(["sahih", "daif"])[0] == 3  # never hidden behind an average
    assert combine(["daif", "daif"]) == (4, "daif", True)
    assert combine(["mawdu"]) == (5, "mawdu", True)


# Wording met in the printed editions, each read by hand before it was put here.
RULINGS_IN_PRINT = [
    ('له علة مهدرة', 'none'),
    ('إسناده جيد، وهذا حديث صحيح. وأخرجه النسائي', 'sahih'),
    ('إسناده ضعيف، ومتنه صحيح، يحيى بن سليم', 'sahih'),
    ('إسناده ضعيف ولكن متن الحديث صحيح', 'sahih'),
    ('إسناده ضعيف لانقطاعه، وقال المصنف بإثره: أبو عبيدة لم يسمع من أبيه، والحديث جيد.', 'daif'),
    ('إسناده ضعيف، ويغني عنه حديث حذيفة، وهو حديث حسن', 'daif'),
    ('إسناده ضعيف لانقطاعه، على أن الحديث صحيح عند المصنف', 'daif'),
    ('إسناده ضعيف. لكن الحديث صحيح بمعناه من حديث أبي هريرة', 'daif'),
    ('رجاله ثقات لكنه منقطع ... ويتحصل أن الحديث صحيح بطرقه', 'sahih'),
    ('إسناده ضعيف جدا وأصل الحديث صحيح يأتي', 'partial'),
    ('إسناده ضعيف لضعف مجالد - ولبعضه شواهد يتقوى بها', 'partial'),
    ('إسناده صحيح، إلا أنه وقع في متنه وهم لشعبة كما سيأتي', 'partial'),
    ('رجاله ثقات رجال الصحيح إلا أن فيه عنعنة قتادة ومتنه صحيح دون قوله : وإذا سجد فشاذ', 'partial'),
    ('إسناده ضعيف، رجاله ثقات، إلا أن الحسن - وهو البصري - مدلس', 'daif'),
    ('إسناده جيد عبد الله بن رجاء: هو الغداني لا باس به من رجال البخاري، ومن فوقه على شرطهما', 'hasan'),
    ('إسناده ضعيف ابن الحوتكية لا يعرف كما قال الذهبي لكن الجملة الأخيرة منه صحيحة', 'partial'),
    ('إسناده ضعيف على نكارة في بعض ألفاظه، علته عبد الرحمن بن ثابت بن ثوبان', 'daif'),
    ('على شرطهما ولا أعلم له علة', 'sahih'),
    ('صحيح دون قوله وواضع العلم الخ فإنه ضعيف جدا', 'partial'),
    ('حديث صحيح، وهذا إسناد رجاله ثقات إلا أنه منقطع، ابن جريج', 'sahih'),
    ('حديث صحيح دون قوله: "ثم يكون الهرج"، الأسود بن سعيد', 'partial'),
    ('إسناد صحيح، لكن رواه مسلم دون قوله: فمن هجر', 'sahih'),
    ('صحيح لغيره، وهذا إسناد ضعيف لجهالة حبيبة، لكن تابعها سباع', 'sahih'),
    ('ضعيف جدا لكن قوله ولا تقوموا صحيح', 'partial'),
    ('ضعيف إلا قوله عم الرجل فصحيح', 'partial'),
    ('ضعيف لكن الشطر الثاني منه صحيح', 'partial'),
    ('ضعيف والصحيح وقفه', 'daif'),
    ('ضعيف بهذا اللفظ', 'daif'),
    ('صحيح بلفظ الماء الدائم', 'partial'),
    ('بعضه صحيح، وبعضه حسن لغيره، وهذا إسناد', 'sahih'),
    ('المرفوع منه صحيح، وهذا إسناد ضعيف لانقطاعه', 'partial'),
    ('إسناده ضعيف جدًا، العباس متروك، لكن الحديث صحيح بلفظ: الحلم والأناة', 'partial'),
    ('صحيح لكن قوله السابعة شاذ والأرجح الأولى بالتراب', 'partial'),
    ('حسن صحيح دون قوله أو نقص فإنه شاذ', 'partial'),
    ('صحيح بشواهده، دون قوله: "وهو أشد بياضًا"، وأخرجه', 'partial'),
    ('إسناده ضعيف كما قال المصنف، لكن صح عن أبي هريرة من قوله كما سيأتي', 'daif'),
    ('منكر بزيادة وتصديق ذلك', 'daif'),
    ('لا بأس به. رواه أبو داود', 'hasan'),
    ('صحيح الإسناد، لكن قوله: "والبتع من العسل" مدرج', 'partial'),
    ('صحيح', 'sahih'),
    ('رجاله ثقات، وانظر ما قبله', 'none'),
    ('صحيح الإسناد وقوله في الرجلين مرتين شاذ', 'partial'),
    ('حسن وروى بلفظ زائرات وهو ضعيف', 'partial'),
    ('على شرط مسلم', 'sahih'),
    ('صحيح على شرط البخاري ومسلم', 'sahih'),
    ('صحيح - لكن ذكر الدراهم شاذ -', 'partial'),
    ('إسناده ضعيف لضعف حجاج بن أرطاة ولكنه حديث حسن بشواهده', 'hasan'),
    ('حديث صحيح، وهذا إسناد ضعيف لضعف صدقة بن موسى، لكن تابعه جعفر بن سليمان', 'sahih'),
    ('ضعيف، لكن الدعاء حسن', 'partial'),
    ('إسناده صحيح على شرط الشيخين. قتيبة: هو ابن سعيد', 'sahih'),
    ('ضعيف وصح منه شطره الأول', 'partial'),
    ('صحيح ق دون قوله قال وكان أبو هريرة', 'partial'),
    ('حسن دون قوله وكان عبد الله', 'partial'),
    ('صحيح إلا الأربع والمحفوظ ركعتان', 'partial'),
    ('صحيح مفرقا إلا الخليسة', 'partial'),
    ('ضعيف إلا المرفوع - «الصحيحة» (310).', 'partial'),
    ('حديث صحيح، رجاله ثقات، وقوله في الإسناد: "محمد بن عثمان بن عبد الله" وهم من شعبة', 'sahih'),
    ('إسناده صحيح رجاله ثقات رجال الشيخين غير أن صحابيه لم يخرج له سوى البخاري', 'sahih'),
    ('إسناداه صحيحان. إلا أن ابن وهب قد وهم في قوله: عبد الرحمن وعبد الله ابن كعب بن مالك', 'sahih'),
    ('إسناده ضعيف. كثير بن عبد الله ضعفه الجمهور، إلا أن البخاري كان حسن الرأي فيه', 'daif'),
    ('شاذ بزيادة: «إذا قلت ... »، والصواب أنه من قول ابن مسعود - «صحيح أبي داود» (891)', 'daif'),
    ('لم يخرجه البخاري وهو على شرطهما', 'sahih'),
    ('ليس على شرط البخاري', 'none'),
    ('على شرط مسلم ولكنه منكر', 'daif'),
    ('أظن أنه هو يعني عمر بن حسن الراسبي الذي وضع هذا', 'mawdu'),
    ('إسناده فيه أم عاصم وما رأيت فيها جرحا ولا تعديلا فهي على شرط ابن حبان', 'none'),
    ('إسناده حسن. ابن عجلان: هو محمد، والليث: هو ابن سعد.', 'hasan'),
    ('إلى قوله عليه الصلاة والسلام " مقعده من النار " إسناده صحيح. وإلى نهاية الحديث الشريف " كذبت عليه " اسناده منقطع', 'partial'),
    ('إلى قوله عليه الصلاة والسلام ولو حبوا: إسناده صحيح', 'partial'),
    ('إسناده ضعيف لجهالة زيد بن ظبيان. وأخرجه الترمذي وقال: هذا حديث صحيح', 'daif'),
    ('إسناده ضعيف ولكن الحديث جيد', 'hasan'),
    ('في إسناده محمد بن حميد وهم ضعفاء. ولكن الحديث صحيح', 'sahih'),
]


@pytest.mark.parametrize(("printed", "cls"), RULINGS_IN_PRINT)
def test_ruling_in_print(printed, cls):
    assert (classify_ruling(printed) or "none") == cls


def test_english_never_contradicts_the_class():
    said = in_english("رجاله ثقات رجال الصحيح، لكنه مرسل", "daif")
    assert "sahih" not in said.lower()


def test_sahih_and_hasan_sahih_count_together():
    """Two scholars calling it sound outweigh one who calls it hasan."""
    assert combine(["sahih", "hasan_sahih", "hasan"])[0] == 1
    assert combine(["hasan_sahih", "sahih"])[0] == 1
    assert combine(["hasan", "hasan", "sahih"])[0] == 2
    assert combine(["hasan", "sahih"])[0] == 2  # a tie takes the lower degree
    assert combine(["daif_jiddan", "mawdu", "daif"])[0] == 5
