"""Words people type for the same thing. Used to widen the word search and to
gloss unfamiliar terms for the meaning search. Hand written, nothing learned.

These lists only help to find narrations. Nothing in them is shown to a reader
as a statement about what a narration means.
"""

from __future__ import annotations

import difflib
import re

from app.text import en_index_text, is_arabic, ur_index_text

GROUPS = [
    "prayer pray praying prayers prayed salat salah salaat salaah namaz namaaz solat sholat",
    "ablution wudu wudhu wuzu wudoo wadu ablutions",
    "ghusl bath bathing ritual-bath janaba junub",
    "tayammum dry-ablution",
    "fasting fast fasts sawm saum siyam roza rozay rozah puasa",
    "charity sadaqah sadaqa sadqa sadaqat alms almsgiving",
    "zakat zakah zakaat zakaah obligatory-charity",
    "pilgrimage hajj haj umrah umra",
    "usury riba interest",
    "funeral janaza janazah janaaza burial bury bier shroud",
    "adultery zina fornication illegal-sexual-intercourse",
    "supplication dua duas duaa invocation invoke",
    "hereafter akhirah akhira",
    "resurrection qiyamah qiyama qiyamat qayamat day-of-judgment day-of-judgement",
    "paradise jannah jannat heaven",
    "wealth money property riches",
    "reward sawab thawab sawaab ajr",
    "hell jahannam hellfire fire",
    "backbiting ghibah gheebah gheebat backbite slander gossip",
    "repentance tawbah tauba tawba toba repent repents",
    "forgiveness istighfar forgive pardon",
    "intention niyyah niyat niyah niyya intentions",
    "patience sabr patiently",
    "marriage nikah nikkah nikaah marry married wedding",
    "dowry mahr mehr dower",
    "divorce talaq talak khula divorced",
    "greeting salam salaam greet greetings",
    "mosque masjid mosques",
    "friday jumuah jumma jummah jumah",
    "eid id festival",
    "tahajjud night-prayer qiyam",
    "taraweeh tarawih",
    "adhan azan athan call-to-prayer",
    "alcohol khamr wine liquor intoxicant intoxicants drunk drunkenness",
    "sacrifice qurbani udhiyah udhiya slaughter",
    "aqiqah aqiqa",
    "satan shaytan shaitan shaytaan iblis devil",
    "antichrist dajjal",
    "quran koran quraan",
    "neighbour neighbor neighbours neighbors",
    "wife wives spouse husband",
    "miswak siwak tooth-stick",
    "debt loan qard borrow debts debtor",
    "anger angry furious",
    "envy hasad jealousy jealous envious",
    "pride arrogance kibr arrogant proud",
    "lying lie lies liar falsehood",
    "honesty truthfulness truth honest truthful trustworthy",
    "kinship ties-of-kinship relatives kin",
    "orphan orphans yatim",
    "hijab veil",
    "medicine cure remedy medication",
    "sick sickness illness disease ill unwell",
    "cupping hijama hijamah",
    "black-seed black-cumin kalonji nigella",
    "music singing musical-instruments",
    "picture pictures image images",
    "dog dogs", "cat cats", "beard beards", "mustache moustache mustaches moustaches",
    "knowledge ilm learning",
    "martyr martyrs shaheed shahid martyrdom",
    "jihad fighting battle",
    "thief stealing theft steal",
    "inheritance heirs heir inherit",
    "bequest wills wasiyyah bequests testament testaments wasaya",
    "food eat eating meal", "sleep sleeping bed",
    "sneeze sneezing", "yawn yawning",
    "travel traveler traveller journey traveling",
    "menstruation menses period haid",
    "faith iman eeman", "piety taqwa taqwah", "remembrance dhikr zikr thikr", "gratitude shukr thankful grateful",
    "lawful halal", "unlawful haram haraam forbidden prohibited", "disliked makruh makrooh",
    "innovation bidah bida bidat biddah", "polytheism shirk", "disbeliever kafir kaffir kuffar infidel", "hypocrite munafiq munafiqun hypocrites hypocrisy",
    "tribulation fitnah fitna trial trials", "predestination qadr qadar taqdeer destiny decree", "grave qabr qabar", "provision rizq risq sustenance",
    "prostration sujud sajda sajdah sujood prostrate", "bowing ruku rukoo", "rakah rakat rakaat raka",
    "fajr subh dawn-prayer morning-prayer", "zuhr dhuhr duhr zohar noon-prayer", "asr afternoon-prayer", "maghrib sunset-prayer", "isha ishaa", "duha dhuha chasht ishraq forenoon-prayer",
    "sermon khutbah khutba", "sahur suhur suhoor sahoor sehri", "iftar iftari", "itikaf itikaaf",
    "kaba kaaba kabah", "arafat arafah", "circumambulation tawaf tawaaf", "qiblah qibla",
    "magic sihr sorcery witchcraft jadoo", "jinn djinn jin", "evil-eye nazar",
    "modesty haya shyness", "kindness kind gentleness gentle", "mercy merciful compassion",
    "witr", "ramadan ramadhan ramzan", "laylat-al-qadr night-of-qadr night-of-decree lailatul-qadr",
]
# Everyday wording, and the words the translations use for it. One way only: a
# question about "dad" should find "father", not the other way round.
EVERYDAY = """
dad, daddy, papa = father
mom, mum, mama, mommy, mummy = mother
~ parents = father, mother
kid, kids, toddler = children
baby, babies, newborn = infant, child
in laws, mother in law, father in law = relatives of the husband
fart, farted, farting, pass gas, passed gas, passing gas, passing wind = breaks wind
pee, peeing, peed = urinate
poop, pooping, toilet, bathroom, washroom, restroom = relieve himself, privy
suicide, kill myself, kill yourself, killing myself, own life, end my life = kills himself
is broke, am broke, im broke, hes broke, shes broke, went broke, bankrupt, cant pay, cannot pay, cant afford = insolvent, hardship
damaged, faulty, flaw, flaws = defect
scam, scammed, scamming, scammer, fraud, trick, tricking = deceive, cheat
stockpile, stockpiling, storing up, hoarding = hoard
silent treatment, not talking to, stopped talking, stop talking, not speaking, mad at, ignore, ignoring, shun, boycott, cut ties = forsake, desert his brother
non muslims, non muslim, unbelievers, unbeliever = disbelievers, infidels, jews or christians
favourite, favorite = most beloved, dearest
taraweeh, tarawih, taraweh, taravih = night prayer in ramadan
already written, predetermined, predestined, pre destined, meant to be = decreed, place written for him
virgins, virgin = houris, wives in paradise
trust in allah, trust allah, trust in god, trust god = rely upon allah
~ scholars, scholar, ulama = learned, people of knowledge
breaks the fast, breaks my fast, breaks your fast, invalidates the fast, invalidate the fast, nullifies the fast, ruins my fast = vomits, make up the fast
ayatul kursi, ayat ul kursi, ayatal kursi, ayah al kursi, throne verse, verse of the throne = ayat al kursi
leaving islam, leave islam, left islam, apostasy, apostate, apostates, ex muslim = changed his religion, turned back from islam
music, song, songs, guitar, musician = musical instruments, singing
name my, naming my, naming a, name a baby, name a child = named on the seventh day
mad = angry
sad, sadness, depressed, depression = grief, sorrow
anxious, stress, stressed, worried, worrying = anxiety, distress
hug, hugging, hugs = embrace
joking, prank, funny = joke
swearing, swear words, cussing, bad words, bad language, insult, insulting = curse, abuse
cologne, deodorant = perfume
gay, homosexual, homosexuality, lgbt = people of lut
betting, bet, bets, lottery, casino, poker = gambling
black magic = magic
ghost, ghosts, demon, demons = jinn, devil
nightmare, nightmares, bad dream = dream
end times, end of time, end of the world, last days, doomsday = the hour, day of resurrection
qiyamah, qiyama, qiyamat, qayamat, judgement day, judgment day, day of judgement, day of judgment = the hour, day of resurrection
~ signs = portents
photo, photos, photography, photograph, drawing, drawings, painting, paintings = picture
hygiene = cleanliness, purification
salary, paycheck = wages
employee, worker, workers, employees, maid = servant, laborer
boss, employer, manager = employs a laborer, wages
job, career = earn
student, students, teacher, school, studying, education = knowledge, learn
sex, intimacy, make love = intercourse
wet dreams = wet dream
breastfeed, breastfeeding = suckling
dating, girlfriend, boyfriend = alone with, mahram
handshake, shaking hands = shake hands
virus, pandemic, covid, coronavirus, epidemic, quarantine, outbreak = plague, contagious
racism, racist = non arab
procrastinate, procrastinating, procrastination = laziness, delay
bullying, bully, mocking, making fun = mock, ridicule
revenge = retaliation
corruption, bribes = bribery
president, government, politician = ruler
rude, polite, etiquette = manners
selfish, greedy, greed = miser
serial killer, murderer, killer = killed, murder
menstruating, periods = menses
oversleep, overslept, slept through = slept and missed the prayer
help me choose, help me decide, make a decision, big decision, choose between = istikhara
isa, eesa = jesus
musa, moosa = moses
ibrahim, ibraheem = abraham
nuh = noah
jibril, jibreel, jibrail = gabriel
sulaiman, sulayman = solomon
prophet yusuf = joseph
prophet dawud, prophet dawood = david
prophet yunus = jonah
firaun, firawn = pharaoh
yajuj, majuj = gog
sahaba, sahabah, sahabi = companions
hijrah, hijra = emigration
ummah, umma = nation
barakah, baraka, barkat = blessing
tawakkul = trust in allah
dunya, duniya = world
amanah = trust
silat ur rahim, silat al rahim = ties of kinship
iddah, idda = waiting period
awrah, awra = private parts
istinja, istinjaa = clean himself with water
khuff, khuffain, khuffayn = leather socks
tasbih, tasbeeh, subhanallah = glory be to allah
alhamdulillah = praise be to allah
inshallah, insha allah = if allah wills
durood, darood, salawat = blessings upon the prophet
bismillah = name of allah
mate, mates, buddy, bestie, pal, pals = friend, companion
roommate, flatmate, housemate = companion, neighbour
brother in law, sister in law = brother of her husband, in laws
converted, convert, reverted, revert, new muslim = embraced islam
grandma, granny, grandad, grandpa = grandmother, grandfather
teen, teens, teenager, teenagers = young, youth
psychic, psychics, fortune teller, fortune tellers, fortune telling, palm reader, palm reading, tarot = soothsayer, diviner
horoscope, horoscopes, zodiac, star sign, star signs, astrologer = astrology
homeless, beggar, beggars = poor, needy
millionaire, billionaire, wealthy = rich
soldier, soldiers, troops, army = expedition, fighters
prisoner, prisoners = captive, captives
refugee, refugees = emigrants
seizure, seizures, epileptic, epileptic fits = epilepsy
stitches, injury, injured, bandage = wounded, wound
headache, migraine, sore, hurts, aching, ache, back pain = pain
hospital, cancer, surgery, diagnosed = ill, sick
doctor, doctors, meds, pills, tablets, pharmacy = treatment, remedy
disabled, disability, wheelchair = blind, lame
miscarriage, miscarried, stillborn, stillbirth = child who died, miscarried
overweight, obese, diet, dieting = filled his stomach
shower, showering, full body wash = take a bath, ritual bath
braids, box braids, dreadlocks, cornrows = plaited hair
extensions, hair extensions, wig, wigs, weave = false hair, lengthens hair artificially
nose job, botox, fillers, plastic surgery, cosmetic surgery = changing what allah has created
condom, condoms, contraception, contraceptives, birth control = coitus interruptus
candle, candles = lamps, fire
pan, pans, pots, plates, dishes, cutlery, cups = utensils, vessels
bacon, ham, pork, sausage, gammon = pig, swine
beer, vodka, whisky, whiskey, booze, alcoholic, hungover, tipsy = wine, intoxicant
wallet, handbag, lost property, found money = picked up a purse, lost thing
car, bus, train, plane, bike, vehicle = mount, riding
sneakers, trainers = sandals, shoes
jeans, hoodie, outfit, fashion, stylish = garment, clothes
gardening, farming, allotment, vegetables, veg = cultivate, sow seeds
cremate, cremated, cremation, ashes = burn, ashes
made out, making out, make out with, snogged = kissed
cheated on, cheating on, cheats on, having an affair, had an affair = adultery
split up, break up, breaking up, leave my husband, leave my wife = divorce
move abroad, moving abroad, move away, settle abroad, emigrate = emigration, leave his parents
rumours, rumors, behind my back, behind his back, behind her back = calumny, backbiting
bragging, brag, flexing, show off, showing off = boast, pride
white lie, fib, fibbing, lied = lie
shoplift, shoplifting, stole, robbed, robbery, burglar, nicked = theft, thief
noisy, noise, blasting, blasts, blaring, loudly = raise the voice
yelling, yells, shouting, screaming = called him, raised his voice
refund = return the goods
donated, donate, donation, donations, charity shop, fundraiser = charity, alms
volunteering, volunteer, volunteered = good deeds
owes, owe = debt
landlord, tenant, rent = hire
inflation, expensive, overpriced = prices
court, lawsuit, lawyer, sue, sued = judge, dispute
everyones life is better, compare myself, comparing myself = look at one who is inferior
if only, regret, regrets, shouldve, should have done = if i had done
propose to, proposed to, proposing, already engaged, got engaged, engaged to = engagement
chores, housework, household chores = serving his family
home late, late at night, middle of the night = enter upon his family at night
pet, pets, hamster, puppy, kitten, rabbit = bird, cat, dog
insects, insect, bug, bugs, pests, spider, spiders, cockroach = ants
beach, ocean, sailing, boat, fishermen, fisherman, fishing = sea
storm, hurricane, tornado = wind, clouds
barber, haircut = shave, hair
manicure = nails
stutter, stuttering, trip over words, mispronounce = falters, finds it difficult
mumbling, drowsy, sleepy, dozing off, nodding off, half asleep = drowsy, dozes
distracted, daydreaming, zoning out, mind wanders = satan, thinks of other things
uneasy, guilty, guilt, disgusting, ashamed = repent, sin
gets angry, lose my temper, temper, furious, rage = angry, anger
apologise, apologize, sorry = forgive
neighbour from hell, nightmare neighbour, guy next door, guy nextdoor, next door = neighbour, harms his neighbour
stingy, tight with money, cheapskate = miser
workout, gym, muscles, bodybuilding = strong
foreigner, foreigners, immigrant, immigrants = stranger
orphanage, foster, fostering, foster child = orphan
veil, headscarf, niqab, hijab, burqa = veil, head covers
extremist, extremists, terrorist, terrorists, terrorism = kharijites, extreme
translation, translator = interpreter
"""
# Headings in which an English word means something else. They are left out when
# everything filed under that topic is gathered.
NOT_ABOUT = {
    "fasting": ["holding fast", "hold fast", "held fast"],
    "lying": ["lie down", "lying down", "lies down", "lying on", "lie on", "lying in"],
    "hell": ["fire has touched", "touched by fire", "cooked", "lamps", "extinguish"],
    "wealth": ["blood money", "diyat", "diya"],
    "greeting": ["delivered later", "paid in advance", "price", "bin salam", "ibn salam", "b salam"],
}
COMMON_STEM = frozenset(["wills"])  # the index would take it for "will"
SYN: dict[str, list[str]] = {}
HEAD: dict[str, str] = {}
for g in GROUPS:
    words = [w.replace("-", " ") for w in g.split()]
    for w in words:
        SYN[w] = words
        HEAD[w] = words[0]
SAID: dict[str, list[str]] = {}
QUIET: set[str] = set()  # lines marked ~ widen the word search only
for line in EVERYDAY.strip().splitlines():
    left, right = line.removeprefix("~ ").split(" = ")
    for w in left.split(", "):
        SAID[w] = right.split(", ")
        if line.startswith("~"):
            QUIET.add(w)

# Urdu and Hindi typed in Latin letters, word for word. "zina ki saza" is read as
# "adultery punishment", which is enough for a search in English.
_URDU_SMALL = """ka ki ke ko se me mein par pe aur ya hai hain ho hota hoti hote kya kia kyun kyu kaise kese kab kahan kaun kis kisi koi jo jab
    bhi nahi nahin karna karne kare karen karta karti dena dene lena lene wala wale wali liye bare baare ek apne apni apna hum mera meri mere agar"""
_URDU = """
saza azab azaab = punishment
fazilat fazail fazeelat = virtue
fayde faide faida fayda = benefits
sawab sawaab ajr = reward
gunah gunaah = sin
maut mout = death
maa = mother
baap = father
walidain waldain = parents
biwi bivi = wife
shohar shauhar = husband
bachay bachon bacha bache aulad = children
beti = daughter
beta = son
bhai = brother
behen behan = sister
padosi parosi hamsaya = neighbour
jhoot jhut = lying
chori = stealing
qatal qatl = murder
sharab = wine
sood = usury
ghussa gussa = anger
khana khane = food
pani = water
sona sone = sleeping
safar = travel
bimari bimar beemar = sickness
shifa ilaj = cure
dost = friend
maal paisa = wealth
mehman = guest
kapde kapray libas = clothes
darhi = beard
parda = veil
aurat auraton khawateen = women
mard = men
shadi = marriage
dozakh = hell
nishani nishaniyan = signs
farishte = angels
maafi mafi = forgiveness
rehmat = mercy
dil = heart
zaban = tongue
haq huqooq = rights
tarika tareeqa tareeka = manner
waqt = time
subah = morning
raat = night
janwar = animals
kutta = dog
billi = cat
khwab = dream
yateem = orphan
gareeb ghareeb = poor
zulm = oppression
insaf = justice
sach = truth
wada = promise
amanat = trust
rishtedar = relatives
musibat = calamity
pareshani = distress
ibadat = worship
neki = good deed
bolna bolne = saying
parhna parhne padhna padhne = reciting
chorna chorne chhorna = abandoning
"""
URDU: dict[str, str] = dict.fromkeys(_URDU_SMALL.split(), "")
for line in _URDU.strip().splitlines():
    left, right = line.split(" = ")
    URDU.update(dict.fromkeys(left.split(), right))

# Small words that settle that a question is in English.
ENGLISH = frozenset(
    """the is are was were what when where which who whom why how do does did can could should would will my your his her their our this that these
    those with without for from about of to and or not if have has i im its there theres""".split()
)
# What a question is about, in Urdu and Arabic and in English. The model that compares across
# languages takes cats for dogs and zakat for the aqiqah, so a fatwa in the other language is
# offered only if it names the same thing. Words after a bar say too little in a question
# ("will", "night"), but do count where they stand in a fatwa.
_SUBJECTS = """
نماز, نمازیں, نمازوں, صلاة | استخارہ, تہجد, تراویح, وتر, جنازہ, جنازے, جمعہ, عید, رکعت, رکعات, جماعت, دعا = prayer prayers pray prays praying prayed salah salat salaah salaat namaz namaaz rakah rakat
روزہ, روزے, روزوں, صوم, صیام, صائم = fast fasts fasting fasted sawm siyam | ramadan ramadhan ramadaan iftar
زکوٰۃ, زکوۃ, زکات, زکاۃ = zakat zakah zakaah zakaat
فطرہ, فطرانہ, صدقہ فطر = fitr fitrah fitra fitrana
حج = hajj haj pilgrimage
عمرہ, عمرے = umrah umra
قربانی, قربانیاں, اضحیہ, اضاحی = qurbani udhiyah udhiya udhiyyah udhhiyah udhiyah | sacrifice sacrifices sacrificial sacrificing slaughter slaughtering
عقیقہ, عقیقے = aqiqah aqiqa aqeeqah aqeeqa
استخارہ, استخارے = istikhara istikharah istikhaarah istikhaara
وضو, وضوء = wudu wudhu wudoo wuzu ablution ablutions
غسل = ghusl | bath baths bathe bathing wash washing washed shower
تیمم = tayammum tayamum
تہجد = tahajjud | night
تراویح = tarawih taraweeh taraaweeh tarawee
اذان = adhan azan athan adhaan azaan athaan
سہو = sahw | forget forgetting forgetfulness forgot
جنازہ, جنازے, غائب = funeral funerals janazah janaza janaazah | absentia absent
میت, مردے, مردہ | مردار, انتقال = dead deceased corpse | died funeral funerals janazah janaza janaazah
قبر, قبروں, قبرستان, قبور = grave graves graveyard cemetery tomb tombs
تعویذ, تعویز = taweez tawiz tawidh amulet amulets talisman talismans | ruqyah
جادو, سحر = magic sihr witchcraft sorcery
جنات = jinn jinns djinn
نظر بد, نظربد, بد نظری, عین = | evil
طلاق, طلاقیں, طلاقوں, طلا ق | خلع = divorce divorced divorces divorcing talaq talaaq talak
خلع = khul khula khulu khulaa
عدت, عدۃ = iddah iddat idda eddah | waiting
نکاح, شادی, زواج = nikah nikaah | marriage marriages marry marrying married wedding
مہر = mahr mehr dowry dower
جہیز = dowry jahez jahaiz
محرم = mahram mahrams muharram
پردہ, پردے, حجاب, نقاب, برقع, برقعہ = hijab hijaab veil veiling niqab niqaab burqa burka purdah pardah | cover covering
حیض, ماہواری, حائض, حائضہ | ایام = menstruation menstruating menstruate menstrual menses period periods haid hayd haidh
نفاس = nifas nifaas postnatal postpartum childbirth
وراثت, میراث, ترکہ, ترکے, جائیداد, جائداد = inheritance inherit inherits inherited heir heirs | estate property properties
وصیت, وصیۃ = bequest bequests wasiyyah wasiyya bequeath | will
سود, سودی, ربا = riba ribaa usury usurious | interest
بینک, بینکوں, بنک, بنوک = bank banks banking
انشورنس, انشورینس, بیمہ, تامین = insurance takaful
قرض, قرضہ, قرضے | ادھار, لون = loan loans debt debts borrow borrowed borrowing lend lending
قسط, قسطوں, اقساط, تقسیط = instalment instalments installment installments
کرپٹو, کرپٹو کرنسی, بٹ کوائن, بٹ کوئن = bitcoin bitcoins crypto cryptocurrency cryptocurrencies
رشوت, رشوۃ = bribe bribes bribery
لاٹری, جوا, جوئے, قمار = gambling gamble lottery lotteries
شراب, خمر, الکحل, الکوحل = alcohol alcoholic wine khamr intoxicant intoxicants liquor beer
سگریٹ, سیگریٹ, تمباکو, نسوار, حقہ, تدخین, دخان = smoking smoke smokes smoker cigarette cigarettes tobacco hookah sheesha shisha snuff
سور, خنزیر, سؤر = pork pig pigs swine
کتا, کتے, کتوں, کلب, کلاب = dog dogs puppy puppies
بلی, بلیاں, بلیوں, قطۃ, قطط = cat cats kitten kittens
مچھلی, سمک = fish
جھینگا, جھینگے = shrimp shrimps prawn prawns
داڑھی, ڈاڑھی, لحیۃ = beard beards
بال, بالوں, شعر = hair hairs
کالا, کالے, کالی, سیاہ, سواد = | black
خضاب, صبغ = | dye dyes dyeing dyed henna
ناخن, ناخنوں = nail nails
ٹخنے, ٹخنوں, اسبال = ankle ankles isbal isbaal
تصویر, تصاویر, تصویریں, فوٹو, تصویر کشی, صور = picture pictures photo photos photograph photographs photography | image images
موسیقی, میوزک, گانا, گانے, گانوں, اغانی = music musical song songs singing instrument instruments
میلاد, مولد, عید میلاد النبی = mawlid milad meelad mawlood mawlud maulid moulood
کرسمس, کریسماس = christmas xmas
سالگرہ, جنم دن, برتھ ڈے = birthday birthdays
شب برات, شب براءت, شب برأت = barat baraat baraah shaban shabaan
معراج = miraj isra israa
جمعہ, جمعے, جمعۃ = friday fridays jumuah jumua jummah jumah
عید = eid
غیبت, غیبۃ = backbiting backbite backbites gheebah gheeba ghibah gossip
کفارہ, کفارے, کفارۃ = expiation expiate expiations kaffarah kaffara kaffaarah atone atonement
منت, نذر = vow vows vowed nadhr
توبہ, توبۃ = repent repents repented repentance tawbah taubah
زنا = zina zinaa adultery fornication
مشت زنی, استمناء, خود لذتی = masturbation masturbate masturbating
سفر, مسافر = | travel travels travelling traveling traveller traveler travelled journey journeys trip musafir
شوہر, خاوند, زوج | میاں = husband husbands | married
والدین, ماں باپ | والد, والدہ, ماں, باپ = parents | parent mother father
بھائی, بھائیوں, اخ = brother brothers sibling siblings
بیٹی, بیٹیوں, بیٹیاں, بنت | لڑکی, بچی = daughter daughters
موبائل = | mobile phone phones cell cellphone smartphone
مسجد, مسجدوں, مساجد = | mosque mosques masjid masjids
قرآن = | quran koran quraan
سونا, سونے, ذہب = gold | golden jewellery jewelry sleep sleeping
"""
SUBJECT: dict[str, frozenset[str]] = {}  # a word in Urdu or Arabic: the English words for it
SUBJECT_EN: dict[str, frozenset[str]] = {}  # and the other way round
for line in _SUBJECTS.strip().splitlines():
    left, right = line.split(" = ")
    urdu, more = ([ur_index_text(w) for w in x.split(",") if w.strip()] for x in f"{left}|".split("|")[:2])
    SUBJECT.update(dict.fromkeys(urdu, frozenset(en_index_text(right.replace("|", " ")).split())))
    SUBJECT_EN.update(dict.fromkeys(en_index_text(right.split("|")[0]).split(), frozenset(urdu + more)))


def subjects(query: str) -> set[frozenset[str]]:
    """What a question names, each as the words for it in the other language: in English for a
    question in Urdu or Arabic script, in Urdu and Arabic for one in English."""
    if not is_arabic(query):
        return {SUBJECT_EN[w] for w in en_index_text(query).split() if w in SUBJECT_EN}
    said = spoken(query)
    return {english for w, english in SUBJECT.items() if f" {w} " in said}


def spoken(text: str) -> str:
    """A text in Urdu or Arabic to look for such words in, with and without the Arabic article."""
    words = ur_index_text(text).split()
    return f" {' '.join(words)} | {' '.join(re.sub(r'^(?:[وبفك]?ال|لل)(?=\w{2})', '', w) for w in words)} "


NOT_ARABIC = re.compile("[\u0679\u0688\u0691\u06ba\u06d2\u06c1\u06be\u06af\u0686\u067e\u0698\u06a9\u06cc]")  # letters of Urdu and Persian
STOP = frozenset(
    """a an and any are as at be been being but by can could did do does doing for from had has have he her him his how i if in into is it its me my of on
    or our shall she should so some than that the their them then there these they this those to too us was we were what when where which who whom whose why
    will with would you your yours about tell say says said hadith hadiths hadeeth narration narrations islam islamic muslim muslims ruling allowed permissible
    ok okay please give show find related regarding concerning according im i'm dont don't does't whats what's many much often really just get got go going thing things
    someone somebody anyone people person guy guys lady one prophet messenger allah god muhammad pbuh saw sahih""".split()
)
# Little words of other languages that would otherwise pass for English or Arabic loans.
FOREIGN = frozenset("ki ka ke ko hai kya se mein aur ka fazilat saza bolehkah apakah yang dan untuk dengan bir ve ile nedir le la les des du est que une peut sur dans der das und ist el los las una por para".split())
PHRASES = sorted((w for w in {*SYN, *SAID} if " " in w), key=len, reverse=True)


def from_urdu(query: str) -> str | None:
    """An English reading of a question in Latin-letter Urdu, if nearly every word is known."""
    ws = en_index_text(query).split()
    mine = [w for w in ws if w in URDU]
    if not mine or any(w in ENGLISH for w in ws) or sum(w in URDU or w in SYN for w in ws) < 0.8 * len(ws):
        return None
    out = " ".join(URDU.get(w, w) for w in ws)
    return re.sub(r"\s+", " ", out).strip() or None


def corrected(w: str) -> str | None:
    """The listed term a misspelt one most likely stands for: wuddhu, tahajud."""
    if len(w) < 4 or w in SYN or w in SAID:
        return None
    near = [m for m in difflib.get_close_matches(w, SYN, n=3, cutoff=0.84) if m[0] == w[0]]
    return near[0] if near else None


def parts(query: str, known=None) -> list[tuple[str, list[str]]]:
    """The query's content words and set phrases, each with its alternatives.
    `known` says how often the translations use a word; one they hardly ever use
    is compared with the listed terms in case it is a misspelling."""
    s = f" {en_index_text(query)} "
    out: list[tuple[str, list[str]]] = []

    def add(w: str, typed: str | None = None) -> None:
        alts = [w, *SAID.get(w, ()), *(SYN.get(w) or SYN.get(w.rstrip("s")) or ()), *([typed] if typed else [])]
        out.append((w, list(dict.fromkeys(alts))))

    for p in PHRASES:
        if f" {p} " in s:
            add(p)
            s = s.replace(f" {p} ", " ")
    for w in s.split():
        if w in STOP or len(w) < 2:
            continue
        typed = None
        if known is not None and known(w) < 5 and (c := corrected(w)):
            w, typed = c, w
        if w not in (x for x, _ in out):
            add(w, typed)
    return out


def terms(query: str, known=None) -> list[list[str]]:
    """The query's content words, each with its alternatives."""
    return [alts for _, alts in parts(query, known)]


def fts_query(query: str, known=None) -> str | None:
    ts = terms(query, known)
    if not ts:
        return None
    return " OR ".join('"' + a.replace('"', "") + '"' for alts in ts for a in dict.fromkeys(alts) if a not in COMMON_STEM) or None


def gloss(query: str, rare=lambda w: True) -> str:
    """'can i pray without wudhu' -> 'can i pray without wudhu (ablution)'.

    Everyday wording always gets its hint. A listed term gets one only if `rare`
    says that the translations hardly use it, since a common word needs none."""
    text = f" {en_index_text(query)} "
    extra: list[str] = []
    for w, _ in parts(query):
        h = HEAD.get(w)
        for x in ([] if w in QUIET else SAID.get(w, [])[:2]) or ([h] if h and h != w and not w.startswith(h[:4]) and rare(w) else []):
            if x not in extra and f" {x} " not in text:
                extra.append(x)
    return query if not extra else f"{query} ({', '.join(extra[:5])})"
