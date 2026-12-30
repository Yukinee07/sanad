"""Sayings that people know by a phrase which the translation words differently.

"Tie your camel" is how everyone remembers Jami' al-Tirmidhi 2517, but the text
says "Tie it and rely upon Allah" and never names the camel. Each line below was
written by hand and read against the narration it points to; a test keeps checking
that the narration exists and holds the word given at the end of the line.

The list only decides what is found first. It says nothing about soundness: a
saying that scholars grade weak is found just as easily, and shown with its grading.

    words of the saying | narrations | a word the narration must contain

A slash separates words that count as the same, an underscore joins a phrase.
"""

from __future__ import annotations

import re

from app.text import ar_bare, ar_norm, en_index_text

_LINES = """
intention/intentions/niyyah/niyah/niyat actions/deeds/action/deed/amal | bukhari:1 | intention
brother/others love/loves/want/wish himself/yourself/themselves | bukhari:13 | brother
cleanliness/purity/purification/hygiene/taharah half faith/iman/eeman | muslim:223 | half
strong wrestler/wrestling/wrestle | bukhari:6114 | anger
strong/strongest man/person controls/control anger/angry | bukhari:6114 | anger
smile/smiling charity/sadaqah/sadaqa/sunnah | tirmidhi:1956 | smiling
do_not/dont/never/not get/be/become angry | bukhari:6116 | angry
world/dunya/life prison believer/believers | muslim:2956 | prison
stranger/traveller/traveler world/dunya/life | bukhari:6416 | stranger
best learn/learns/learning teach/teaches/teaching quran/koran | bukhari:5027 | teach
seek/seeking/learning/acquiring knowledge/ilm obligatory/obligation/duty/compulsory/fard/mandatory | ibnmajah:224 | seeking
paradise/heaven/jannah/jannat feet/foot mother/mothers/mom/mum/mums/moms | nasai:3104 | paradise
speak/say good/well silent/silence/quiet | bukhari:6018 muslim:47a | good
religion/deen sincerity/sincere/advice/naseeha/nasiha/naseehah/goodwill | muslim:55a | sincer
leave doubt/doubts/doubtful/doubtful_things | tirmidhi:2518 nasai:5711 | doubt
leave/leaving concern/concerns/business excellence/perfection/islam/good | tirmidhi:2317 | concern
every/all/any intoxicant/intoxicants haram/unlawful/forbidden/prohibited | muslim:2003a bukhari:4343 | intoxica
upper/giving hand better lower/taking/receiving | bukhari:1429 | upper hand
dies/death/dead/die three/3 deeds/things/charity/actions continue/continues/continuous/ongoing/end/ends/except/benefit | muslim:1631 | recurring
good/kind word charity/sadaqah/sadaqa | bukhari:2989 | word
look/looks/looking appearance/appearances/faces/bodies/wealth hearts/heart/deeds | muslim:2564c | heart
imitates/imitate/imitating/copies/copying people/nation/disbelievers/kuffar/non_muslims | abudawud:4031 | copies
black seed/seeds/cumin | bukhari:5688 bukhari:5687 | black
two/2 rakats/rakahs/rakat/rakah/raka/rakaat fajr/dawn better world | muslim:725a | world
first/1st judged/questioned/asked/accountable/account/reckoned prayer/salah/salat/namaz | tirmidhi:413 nasai:465 | first
between disbelief/kufr/shirk/faith abandon/abandoning/leaving/leave/missing/neglect/neglecting prayer/salah/salat/namaz | muslim:82a tirmidhi:2621 | prayer/salat
fast/fasting/sawm shield/protection | bukhari:1904 bukhari:1894 | shield
fast/fasting/sawm for_me reward | bukhari:1904 bukhari:5927 | for me
laylatul/lailatul/laylat/lailat/night qadr/decree/power last/ten/10/odd/when/which | bukhari:2017 bukhari:2020 | qadr
signs/sign hypocrite/hypocrites/munafiq/hypocrisy | bukhari:33 bukhari:34 | hypocrite
seven/7 destructive/major/great/deadly/greatest sins/sin | bukhari:2766 bukhari:6857 | seven
allah/god beautiful beauty | muslim:91a | graceful/beaut
rich/richness/riches/wealth contentment/content/soul/heart true/real/having/many/possessions | bukhari:6446 | wealth
believers/ummah/muslims one/single body | bukhari:6011 muslim:2586a | body
believer/mumin bitten/stung/bite twice/hole/same | bukhari:6133 | twice
dua/supplication/duaa worship/ibadah/essence | tirmidhi:2969 abudawud:1479 | supplication/dua
dua/supplication/duaa between adhan/azan/athan/adhaan iqamah/iqama/iqaamah | abudawud:521 tirmidhi:212 | iqama/iqamah
surah/sura/chapter mulk/tabarak/kingdom | tirmidhi:2891 tirmidhi:2890 abudawud:1400 | surah
ikhlas/ikhlaas/qul_huwa_allahu_ahad third/one_third | bukhari:5013 muslim:811a | third
kahf ten/10/dajjal/first | muslim:809a | kahf
kahf friday/jumuah/jummah/jumma | mishkat:2175 | friday
last two/2 verses/ayahs/ayat/ayaat/verse baqarah/baqara/baqra | bukhari:5009 muslim:807a | two
ayatul/ayat/ayat_al/verse kursi/throne sleep/sleeping/satan/shaytan/devil/night/bed/protection | bukhari:2311 bukhari:5010 | kursi
ayatul/ayat/ayat_al/verse kursi/throne greatest/best/virtue/benefits/reward | muslim:810 | greatest
ayatul/ayat/ayat_al/ayatal/ayah/verse kursi/throne | muslim:810 bukhari:2311 bukhari:5010 | kursi/greatest
builds/build/building/built mosque/masjid paradise/house/jannah/reward/allah | bukhari:450 muslim:533b | mosque
six/6 days/fasts/fasting shawwal | muslim:1164a | shawwal
fast/fasting arafah/arafat/arafa | muslim:1162b | arafa
fast/fasting ashura/ashoora/aashura/muharram/10th_muharram | bukhari:2004 muslim:1162b | ashura
fast/fasting monday/mondays thursday/thursdays | tirmidhi:747 tirmidhi:745 | monday
miswak/siwak every/prayer/hardship/difficult/burden | bukhari:887 | siwak
73/seventy_three/72/sects/divided/firqa sects/groups/sect/ummah/divide/split/firqas | abudawud:4597 abudawud:4596 tirmidhi:2641 | seventy
ummah/nation/community agree/unite/gather error/misguidance/misguided | tirmidhi:2167 ibnmajah:3950 | misguid/deviation
caliphate/khilafah/khilafat/khilaafah/caliphs thirty/30 | abudawud:4646 tirmidhi:2226 | thirty
women/woman majority/most/mostly/more hell/hellfire/fire/jahannam | bukhari:304 bukhari:29 | fire
woman/women/hawwa/eve rib/crooked | bukhari:3331 muslim:1468a | rib
best wife/wives/family/husband | tirmidhi:3895 ibnmajah:1977 | best
marriage/marry/marries/nikah/nikkah/married half | mishkat:3096 | half
marry/marries/married/marriage four/4 wealth/beauty/religion/reasons/things/lineage/deen | bukhari:5090 | four
young/youth marry/marriage/afford | bukhari:5066 | young
parent/parents/father/fathers gate/door middle/paradise/heaven/jannah | tirmidhi:1900 | gate
pleasure/anger/pleased/wrath/displeasure allah/lord/god parent/parents/father | tirmidhi:1899 | pleasure
neighbour/neighbor/neighbours/neighbors hungry/hunger/starving/starves full/fill/believer/while/sleeps/stomach/not | adab:112 | hungry
neighbour/neighbor/neighbours/neighbors gabriel/jibreel/jibril/inherit/heir/heirs/inheritance | bukhari:6014 bukhari:6015 | neighbor
mercy/merciful earth heaven/heavens/sky/above | abudawud:4941 tirmidhi:1924 | merc
mercy/merciful show/shows/shown/shown_mercy not/doesnt/dont/without | bukhari:5997 bukhari:6013 | merc
dog/dogs water/thirsty/thirst forgiven/prostitute/man/shoe/well/gave/drink | bukhari:3321 bukhari:2363 | dog
cat/cats starved/hell/tied/locked/woman/imprisoned/fire/punished/lady | bukhari:3482 bukhari:2365 | cat
allah/god more merciful/mercy/loves/loving mother | bukhari:5999 | merciful
mercy prevails/prevailed/overcomes/overpowers/precedes/preceded/outweighs/exceeds/over/greater wrath/anger | bukhari:3194 bukhari:7404 | mercy
allah/god happy/happier/joy/pleased/rejoices repentance/repents/repent/tawbah/tauba camel/servant/slave/desert/lost | bukhari:6309 muslim:2747a | repent
adam sin/sins/sinner/sinners best/every/all repent/repents/tawbah | tirmidhi:2499 ibnmajah:4251 | repent
man/person killed/killer/murdered/murderer/kill 99/ninety_nine/hundred/100 | bukhari:3470 muslim:2766a | ninety
deeds/actions/judged last/endings/end/final/ending results/end/ones/last/final/endings/ending/action/actions/deeds | bukhari:6607 | last
consistent/regular/constant/continuous/consistently/regularly deeds/deed/small/actions/beloved/action small/few/little/beloved/best/most/deeds/deed | bukhari:6464 | regular
religion/deen/islam easy/ease overburden/extreme/burden/extremism/overwhelm/overcome/is | bukhari:39 | easy
make/making easy/easier/easier_things difficult/hard/hate/glad/repulse | bukhari:69 bukhari:6125 | hard/difficult
haya/modesty/shyness/shy/bashfulness/modest faith/iman/part/branch/good | bukhari:24 bukhari:6117 | haya
branches/branch faith/iman/eeman | muslim:35b bukhari:9 | branch
sweetness/taste faith/iman/eeman | bukhari:16 | sweetness
islam built/based/founded five/5/pillars | bukhari:8 | five
five/5 pillars islam | bukhari:8 | five
gabriel/jibreel/jibril ihsan/ihsaan/islam/iman/questions/taught/faith/came/hadith hadith/iman/faith/ihsan/ihsaan/religion/islam | muslim:8a bukhari:50 | islam
ihsan/ihsaan worship/see/sees/what/meaning/excellence | bukhari:50 muslim:8a | worship
halal/lawful clear/evident haram/unlawful/forbidden | bukhari:52 | evident
piece/lump/morsel/organ flesh/body/heart heart/body/sound/corrupt/good/whole | bukhari:52 | heart
love/loving world/dunya hate/hatred/hating/dislike/fear death | abudawud:4297 | wahn
wahn/weakness_of_heart | abudawud:4297 | wahn
knowledge taken/removed/disappear/lifted/away/taking scholars/scholar/ulama/learned/dying/death | bukhari:100 | knowledge
path/road/way/travels/treads knowledge paradise/jannah/heaven/easy/seeking/seek | muslim:2699a tirmidhi:2646 | knowledge
heirs/heir/inheritors/inherit scholars/scholar/ulama/learned/knowledge prophets/prophet/anbiya | abudawud:3641 tirmidhi:2682 | heirs
lie/lies/lying/lied/attributes/fabricate/fabricates/falsely about/against/prophet/me/hadith seat/fire/hell/intentionally/deliberately/purpose | bukhari:110 bukhari:107 | lie
convey/pass/spread verse/ayah/sentence/me even/one/single/from | bukhari:3461 | convey
every/all innovation/bidah/bida/bidat/bidaa misguidance/astray/error/hell/fire | muslim:867a abudawud:4607 | innovation
innovates/introduces/innovate/innovated/new/adds matter/religion/islam/deen/thing/something rejected/reject/not_from/belong | bukhari:2697 muslim:1718a | rejected
hold/cling/follow/stick/adhere sunnah/sunna caliphs/khulafa/khalifas/molar/molars/guided/teeth | abudawud:4607 tirmidhi:2676 | sunnah
change/changes/sees/see/stop evil/wrong/munkar hand tongue/heart | muslim:49a | hand
muslim/muslims safe tongue/hand/harm | bukhari:10 | tongue
killer/kills/killed/murderer killed/both/victim hell/fire swords/sword/both/two_muslims | bukhari:31 | fire
abuse/abusing/insult/insulting/cursing/curse muslim/believer fighting/killing/fisq/kufr/disbelief/sin/evil/wickedness | bukhari:48 bukhari:6044 | muslim
backbiting/backbite/gheebah/ghibah/gheebat what/true/meaning/definition/mean/defined/is | muslim:2589 abudawud:4874 | brother
gossip/gossiper/tale_bearer/tale/namimah/talebearer/slanderer paradise/enter/jannah/heaven | bukhari:6056 | paradise
two/2 graves/grave/people punished/torment/tortured/punishment urine/gossip/backbiting/calumnies/leaf | bukhari:216 bukhari:1361 | grave
suspicion/suspicious/assume/assuming/assumptions/assumption | bukhari:6064 bukhari:6066 | suspicion
envy/jealousy/hasad/jealous consumes/eats/burns/destroys/devours/fire good/deeds/wood | abudawud:4903 | envy
envy/jealousy/hasad/jealous two/2/only/allowed/permissible quran/wealth/cases/persons/people/things/two/except | bukhari:73 bukhari:5025 | wealth
pride/arrogance/kibr/arrogant/proud mustard/atom/paradise/enter/jannah/atoms | muslim:91a muslim:91c | pride
gold silk men/man/males | tirmidhi:1720 nasai:5148 | silk
dog/dogs pet/pets/keep/keeping/own/owning/house/home/indoors | bukhari:5480 muslim:1574a bukhari:3225 | dog
fold/folding/folded/cross/place/placing/put/hold/keep hand/hands/arms pray/prayer/praying/salah/salat/namaz | bukhari:740 abudawud:755 tirmidhi:252 | hand
zakat/zakah/zakaat gold/dinar/dinars | abudawud:1573 ibnmajah:1791 | dinar/dinars
woman/women/female leader/leaders/leadership/ruler/rulers/president/queen/politics | bukhari:7099 bukhari:4425 | woman/queen/daughter
yasin/yaseen/yaasin/yaseen_is/ya_sin heart | tirmidhi:2887 | ya sin/yasin
angels enter/house/home dog/dogs/picture/pictures/image/images | bukhari:3225 bukhari:3322 | angels
picture/pictures/image/images/drawing/statue/statues makers/maker/punished/punishment/severe/worst/most | bukhari:5950 | punish
evil eye/ayn real/true/fact/exist/truth | bukhari:5740 muslim:2188 | evil eye
contagion/contagious/contagious_disease no/omen/omens/disease/superstition/islam/there | bukhari:5757 bukhari:5717 | adwa
plague/epidemic/pandemic/lockdown land/enter/leave/place/country/city/quarantine | bukhari:5728 bukhari:5729 | plague
every/all disease/illness/sickness/ailment cure/treatment/remedy | bukhari:5678 | treatment
zamzam/zam_zam water/drink/drunk/intention/purpose | ibnmajah:3062 | zamzam
ajwa/ajwah/seven_dates date/dates/poison/magic/morning/eats | bukhari:5445 | ajwa
fly/flies drink/wing/wings/dip/cup/vessel | bukhari:3320 | fly
eat/eating/eats/drink/drinking right/left hand | muslim:2020a bukhari:5376 | hand
stomach/belly/eat/eating third/one_third food/water/air/drink/breath/worst/vessel | tirmidhi:2380 ibnmajah:3349 | third
stomach/belly worst/evil vessel/container/filled/fill | tirmidhi:2380 ibnmajah:3349 | worse
bismillah/name_of_allah forget/forgot/forgets/forgetting eating/eat/food | abudawud:3767 tirmidhi:1858 | forget
sneeze/sneezes/sneezing say/reply/alhamdulillah/yarhamukallah/respond/what | bukhari:6224 | sneezes
yawn/yawning/yawns satan/devil/shaytan/hand/islam/mouth/cover | bukhari:3289 bukhari:6223 | yawn
spread salam/salaam/peace/greeting/greetings love/paradise/yourselves/among | muslim:54a | love
rights/duties muslim/muslims over/six/five/another/6/5/brother | muslim:2162b bukhari:1240 | five/six
visit/visiting/visits sick/ill seventy/angels/reward/70/70000/paradise | tirmidhi:969 abudawud:3098 | seventy
patience/patient/sabr first/stroke/shock/calamity/beginning/true/real first/stroke/shock/calamity/beginning | bukhari:1302 bukhari:1283 | patien
amazing/wonderful/strange/amazing_affair affair/affairs/believer/case believer/good/affair/affairs | muslim:2999 | believer
thorn/fatigue/hardship/illness/pain/prick sins/sin/expiates/expiation/forgiven/removes/wipes | bukhari:5641 | thorn/sins
greatest/greater/great reward trial/trials/tribulation/test/tests/calamity/hardship | tirmidhi:2396 ibnmajah:4031 | reward
prophets/people most/severely/severe tested/tried/trials/trial/test/afflicted | tirmidhi:2398 ibnmajah:4023 | prophets
remember/remembering/remembrance/frequently death/destroyer destroyer/pleasures/often/frequently/much | tirmidhi:2307 ibnmajah:4258 | sever/severer/destroyer
grave first/1st stage/station/stages/stop | tirmidhi:2308 | first
two/2 blessings/blessing/favours/favors health/time/free | bukhari:6412 | health
sun rises/rise/rising/risen west | bukhari:4635 muslim:157a | west/setting
tall/high/lofty buildings/building/towers/skyscrapers hour/shepherds/sign/signs/barefoot/day/end/last/competing/compete | muslim:8a bukhari:50 | building/buildings
time pass/passes/shrink/contract/quickly/fast/short/speed/faster/goes hour/year/month/sign/signs/week/day/end/last/quickly/before | tirmidhi:2332 bukhari:1036 | time
dajjal/antichrist eye/eyed/one_eyed/blind/kafir/forehead | bukhari:7131 bukhari:3439 | eye
jesus/isa/eesa descend/descends/return/returns/come_back/coming/second_coming/cross/pigs/come | bukhari:2222 bukhari:3448 | cross
jews/jew stone/tree/trees/rock fight/muslims/behind/hour/kill/say | muslim:2922 bukhari:2926 | jew
last person/man/one/people enter/leave/out paradise/jannah/heaven/hell | bukhari:6571 muslim:186a | last
eye/eyes seen ear/ears/heard | bukhari:3244 bukhari:7498 | ear
eight/8 gates/doors/gate paradise/jannah/heaven | bukhari:3257 | eight
seven/7 shade/shaded/shadow | bukhari:660 bukhari:1423 | shade
light/easy tongue heavy scale/scales/balance | bukhari:6406 bukhari:7563 | tongue
two/2 words/phrases/statements heavy/beloved/scale/scales/loved | bukhari:6406 bukhari:7563 | dear
hawla/hawl/quwwata treasure/treasures/meaning/paradise/virtue/reward | bukhari:6384 bukhari:4205 | treasure
sayyidul/master/best/chief/sayyid istighfar/forgiveness_dua/istigfar/astaghfirullah | bukhari:6306 | forgiveness
allah/lord/god descends/comes_down/comes/lowest/nearest lowest/heaven/night/third/last | bukhari:1145 | third
closest/nearest servant/slave/allah/lord/we/person prostration/prostrating/sujood/sujud/sajdah/sajda | muslim:482 | prostrat
servant/slave thinks/think/expects/expectation i_am/allah/me/as | bukhari:7405 | thinks
sick/ill/hungry/thirsty visit/feed/fed/visited i_was/me/allah/son_of_adam | muslim:2569 | sick
forbidden/prohibited/made oppression/injustice/zulm myself/servants/unlawful/haram | muslim:2577a | oppression
fear/beware/curse/dua/supplication/prayer oppressed/wronged | bukhari:2448 bukhari:1496 | oppressed
help/support brother/muslim oppressor/oppressed/oppressing | bukhari:2443 bukhari:2444 | oppress
hide/hides/cover/covers/conceal/conceals/screen/expose faults/fault/sins/sin muslim/brother/others/another/someone | bukhari:2442 muslim:2699a | screen/conceal/conceals
relieve/relieves/removes/helps hardship/distress/burden/suffering/difficulty believer/muslim/brother/someone | muslim:2699a | brother
thank/thanks/thankful/grateful people allah/god not/doesnt/who | abudawud:4811 tirmidhi:1954 | thank/grateful
charity/sadaqah/sadaqa/giving decrease/decreases/reduce/reduces/diminish/lessen wealth/money | muslim:2588 | charity
left/right hand/hands left/right/know charity/gives/secret/secretly/give/doing | bukhari:1423 bukhari:660 | right hand
half date fire/hell/charity/save/protect | bukhari:1417 bukhari:6023 | half
orphan/orphans paradise/fingers/together/care/sponsor/looks_after/like_this/guardian/sponsoring/caring | bukhari:6005 bukhari:5304 | orphan
widow/widows poor/needy/jihad/help/helping/looks_after | bukhari:5353 bukhari:6007 | widow
daughters/daughter/girls two/three/raise/raises/raising/fire/shield/paradise/2/3 | muslim:2631 bukhari:5995 | girls/daughters
children/child/kids pray/prayer/salah/praying/namaz seven/ten/age/7/10/beat | abudawud:495 abudawud:494 | seven
born/child/children/newborn/every fitrah/fitra/pure/natural/parents/muslim jew/christian/parents/fitrah/fitra/born | bukhari:1358 bukhari:1385 | parents
every/each/all/one shepherd/guardian/shepherds responsible/flock/you | bukhari:893 bukhari:7138 | responsible
cheats/cheat/cheating/deceives/deceive/deceiving us/one_of_us/not_from_us/not_of_us/me | muslim:101 muslim:102 | us
honest/truthful/trustworthy merchant/trader/businessman/merchants/seller/traders prophets/martyrs/truthful/reward/paradise | tirmidhi:1209 ibnmajah:2139 | truthful/trustworthy
pay/wage/wages worker/workers/laborer/labourer/employee/employees sweat/dries/dry/before/on_time/late | ibnmajah:2443 | sweat
riba/interest/usury/ribaa curse/cursed/curses witness/writer/giver/takes/gives/taker/records/writes/two_witnesses | muslim:1598 tirmidhi:1206 | witness
bribe/bribery/bribes/bribing curse/cursed/curses/ruling/islam/haram | abudawud:3580 tirmidhi:1337 | bribe
judges/judge three/3/two hell/paradise/fire | abudawud:3573 ibnmajah:2315 | three
obey/obedience/obeying creation/sin/creator/disobedience/ruler/disobedience_to_allah/parents allah/creator/sin/disobedience/good/evil | bukhari:7257 bukhari:7144 | obe
best/greatest jihad word/truth/tyrant/unjust/tyrannical/speaking | abudawud:4344 tirmidhi:2174 | jihad
paradise/jannah/heaven shade/shadow/shades/shadows sword/swords | bukhari:2818 | shade
martyr/martyrs/shaheed/shahid six/72/virgins/houris/wives/rewards/seventy_two/virgin/hoor/hoors | tirmidhi:1663 ibnmajah:2799 | six
72/seventy_two virgins/houris/wives/virgin/hoor | tirmidhi:1663 ibnmajah:2799 tirmidhi:2562 | seventy
martyr/martyrs/shaheed/shahid types/kinds/plague/drowning/drowned/stomach/five/seven/drowns/burned | bukhari:2829 abudawud:3111 | martyr
kill/killing/killed women/children war/battle/jihad | bukhari:3014 bukhari:3015 | women
three/3 mosques/masjids/journey/travel only/mosques/masjids/journey/travel | bukhari:1189 | three
prayer/salah/pray/praying prophets/medina/madinah/nabawi/my mosque/masjid thousand/1000/better | bukhari:1190 | thousand
house/grave pulpit/minbar garden/gardens/rawdah/paradise/riyadh | bukhari:1195 bukhari:1196 | garden
hajj/haj born/newborn/mother/sinless/sins returns/return/born/day/newborn/free/forgiven | bukhari:1521 bukhari:1820 | born
umrah/umra ramadan/ramadhan/ramzan hajj/equal/like/reward/equals/equivalent | bukhari:1782 tirmidhi:939 | ramadan
accepted/mabrur/mabroor hajj/haj paradise/reward/jannah/meaning | bukhari:1773 | paradise
ramadan/ramadhan/ramzan gates/devils/satan/shaytan/chained/opened/gate/doors/shayateen | bukhari:1899 bukhari:3277 | gates
fasts/fast/fasting/prays/stands/pray ramadan/ramadhan/ramzan faith/sins/forgiven/iman/hope/previous | bukhari:38 bukhari:2014 | sins
suhoor/suhur/sehri/sahur/sahoor/suhr blessing/barakah/baraka/blessings/eat/food | bukhari:1923 | blessing
hasten/hastening/hurry/early/delay/quickly iftar/breaking/break/iftaar/breakfast fast/good/people/prayer/iftar | bukhari:1957 | hasten
false/lying/lies/bad speech/words/talk/statements/lies/lying/statement fasting/fast/fasts food/drink/need/allah/hunger/leave/give_up/ramadan | bukhari:1903 | need
fasting/fast two/musk/breath/smell/mouth/pleasures/joys/joy/happiness musk/breath/smell/pleasures/joys/happiness/person/joy | bukhari:1904 | musk
congregation/jamaah/jamaat/jamat/jamaa prayer/salah/pray/praying/salat 27/twenty_seven/25/times/better/degrees/reward/virtue | bukhari:645 muslim:650a | congregation
fajr isha/esha hypocrites/hypocrite/heavy/heaviest/hardest/difficult/burdensome/crawl | bukhari:657 | hypocrites
isha/esha fajr/congregation/jamaah half/whole/entire/night | muslim:656a | night
straighten/straight/straightening rows/row/lines/line | bukhari:723 bukhari:722 | rows
pray seen/saw/see me/praying/pray | bukhari:631 | pray
no prayer/salah/salat fatiha/fatihah/faatiha/opening | bukhari:756 | prayer
amen/ameen/amin/aameen angels/imam/fatiha/coincides/sins/loud/loudly | bukhari:780 | amin
friday/jumuah/jummah/jumma best day/sun/adam/week | muslim:854a | friday
friday/jumuah/jummah/jumma hour/time dua/answered/accepted/asks/supplication/special/granted | bukhari:935 muslim:852a | friday
friday/jumuah/jummah/jumma bath/ghusl/shower/bathing obligatory/wajib/compulsory/necessary/must/bathe/every/sunnah | bukhari:877 bukhari:879 | bath
night/tahajjud/qiyam prayer/salah best/after obligatory/fard/best/compulsory | muslim:1163a | night
night/witr prayer/pray two two/one/witr | bukhari:990 | two
duha/doha/chasht/forenoon/ishraq joint/joints/charity/bones | muslim:720 | charity
river five/door/bath/prayers prayers/dirt/bath/day/five/sins | bukhari:528 | river
istikhara/istikharah/istikhaarah/estikhara | bukhari:6382 | istikhara
blind/blind_man mosque/masjid/guide/adhan/home/congregation/excuse | muslim:653 | blind
wudu/ablution/wudhu/wuzu/wudoo sins/sin wash/fall/water/washed/forgiven/away/off/leave/drops | muslim:244 muslim:245 | sin
wudu/ablution/wudhu/wuzu/wudoo bright/white/shining/light/limbs/faces/radiant/glow | bukhari:136 muslim:246b | bright/al-ghurr
good/true/righteous dream/dreams prophecy/prophethood/part/forty_six/46 | bukhari:6983 bukhari:6987 | forty
see/saw/seen/seeing/sees prophet/me/muhammad dream/dreams/sleep/dreamt | bukhari:6994 bukhari:110 | dream
bad/nightmare/nightmares/evil/scary dream/dreams/nightmare/nightmares/do spit/left/seek/what/refuge/see/do | bukhari:3292 bukhari:7044 | dream
leper/bald blind/bald three/man/angel/men/story/and | bukhari:3464 | bald
cave three/3/men/rock/people/trapped rock/deeds/men/story/trapped/good/three | bukhari:2215 bukhari:3465 | cave
with/be whom/who/those/one love/loves/loved resurrection/day/be/will/person | bukhari:3688 bukhari:6169 | love
religion/way/deen friend/friends/close_friend/intimate follows/look/choose/careful/upon/same/on/follow | abudawud:4833 tirmidhi:2378 | friend
good/bad companion/friend/friends/company/companions musk/perfume/blacksmith/bellows/like/example/seller | bukhari:5534 bukhari:2101 | musk
souls/spirits/soul troops/recruited/soldiers/armies/conscripted/recognize/know/army | bukhari:3336 muslim:2638a | recruited/troops
allah/god loves/love servant/person/slave/someone/man gabriel/jibril/jibreel/angels/people/heaven | bukhari:3209 bukhari:6040 | gabriel
visit/visited/visits/visiting brother/friend village/town/angel/sake | muslim:2567a | angel
ignore/ignoring/desert/avoid/boycott/shun/forsake/abandon/not_talk/not_speak/silent_treatment/not_talking friend/brother/muslim/someone/sister/family/people | bukhari:6077 muslim:2560a | three
more_than_three/three/3 days/nights brother/talk/speak/speaking/talking/friend/desert/angry | bukhari:6077 muslim:2560a | three
reconcile/reconciling/reconciliation/peace_between better/people/between/fasting/degree/relations | abudawud:4919 tirmidhi:2509 | putting things right/making peace/peace
lie/lying/lies/lie_to allowed/permissible/halal/ok/okay/permitted/three/situations/wife/reconcile | tirmidhi:1939 muslim:2605a | peace/reconcil
truth/truthfulness/honesty/truthful leads/righteousness/paradise/lead righteousness/paradise/lying/hell/lies/jannah | bukhari:6094 | righteousness
second/another/repeat look/glance/looks/glances women/woman/first/follow/yours/one/ali | abudawud:2149 tirmidhi:2777 | glance/look
man/woman/alone/khalwa/boy woman/girl/alone/man/together third/devil/satan/shaytan/alone/together | tirmidhi:2165 bukhari:5233 | alone/seclusion
hair/wig/wigs/extensions extensions/extension/wig/wigs/false/cursed/curse/adds/lengthen/haram | bukhari:5934 bukhari:5937 | hair
tattoo/tattoos/tattooing/tattooed | bukhari:5937 bukhari:5931 | tattoo
beard/beards grow/trim/moustache/mustache/shave/obligatory/length/wajib/shaving/ruling | bukhari:5892 bukhari:5893 | beard
garment/clothes/trousers/pants/isbal/robe/thobe/izar ankles/ankle/below_ankles/drag/dragging/isbal/drags/trailing | bukhari:5787 bukhari:5783 | garment/izar
fitrah/fitra five/5/ten/10/nails/circumcision/moustache/pubic | bukhari:5889 muslim:261a | moustache
dice/backgammon/chess play/plays/pork/haram/game/swine/blood/playing/ruling/islam | muslim:2260 abudawud:4938 | backgammon/chess/dice
alcohol/wine/khamr ten/cursed/curse/seller/carries/curses/10/squeezes | tirmidhi:1295 abudawud:3674 | wine
music/musical_instruments/songs/singing/song haram/halal/allowed/islam/instruments/listening/ruling/listen/permissible/forbidden/sin/music | bukhari:5590 abudawud:4924 ibnmajah:4020 | musical/pipe/instruments
where allah/god | muslim:537a abudawud:930 abudawud:3282 | where
favourite/favorite/beloved/most_beloved/loved/love wife/person/wives/woman most/prophet/prophets/favourite/favorite/beloved | bukhari:3662 bukhari:4358 | beloved/love
tie/tied/tying camel/camels trust/allah/first/rely/your/god/then/and | tirmidhi:2517 | tie
name/naming/names baby/newborn/child/son/daughter/babies when/seventh/day/after/newborn/first | tirmidhi:2832 abudawud:2838 | seventh
taraweeh/tarawih/taraweh/taravih/travih rakats/rakahs/rakat/rakah/raka/how_many/eight/twenty/20/8/11/eleven/rakaat | bukhari:1147 bukhari:2013 malik:6-4 malik:6-5 | raka/rakas/rak
taraweeh/tarawih/taraweh/taravih | bukhari:2010 bukhari:2012 bukhari:2013 | ramadan/mosque
good/excellent/nice/hasana bidah/bida/innovation | bukhari:2010 muslim:1017a | excellent/good
non_muslims/non_muslim/christians/jews/disbelievers/kuffar/kafir/unbelievers paradise/heaven/jannah/saved/hell | muslim:153 bukhari:3062 | muslim/jews
written/decreed/destined/predetermined/predestined/fate/qadr/qadar/decree try/deeds/bother/why/effort/strive/work/act | bukhari:4949 bukhari:1362 muslim:2648a | written/pens
breaks/invalidates/invalidate/nullifies/nullify/breaking/ruins fast/fasting/roza | abudawud:2380 tirmidhi:720 bukhari:1936 bukhari:1933 | fast
how_many/five/5/times prayers/pray/times/salah/prayer day/daily/night | bukhari:46 abudawud:425 bukhari:349 | prayers
leaving/leaves/leave/apostasy/apostate/apostates/apostatize/left/changes islam/religion/punishment/ruling/apostasy | bukhari:6922 bukhari:3017 | religion
prophet/muhammad/prophets/pbuh die/died/death/passed_away/last_moments/dying how/when/where/cause/age/last | bukhari:4449 bukhari:4442 bukhari:4446 bukhari:4428 | died/death/ailment
kill/killing/killed/murder non_muslims/non_muslim/dhimmi/mu_ahid/muahid/disbelievers/christians/treaty/innocent | bukhari:3166 bukhari:6914 | treaty/pledge
treat/treatment/rights/kind/kindly/hit/beat women/wife/wives/woman well/rights/kindly/husband/islam/wife/kind/farewell | tirmidhi:1163 ibnmajah:1851 abudawud:2142 | women/wife
actions/deeds/things most/best/dearest/beloved allah/god prayer/time/parents/deeds/actions/deed/what | bukhari:527 bukhari:5970 | prayer
who/most deserving/deserves/right/worthy good/company/treatment/mother/kindness/companionship | bukhari:5971 muslim:2548a | mother
mother three/3/times/then father/times | bukhari:5971 muslim:2548a | mother
ties/kinship/relatives/family_ties/silat/rahim cut/cuts/severs/sever/break/severing/breaks/cutting paradise/enter/ties/family/sin | bukhari:5984 | paradise
slept_through/sleep_through/slept_past/slept_in/oversleep/overslept/forgot/forget/forgets/missed/miss prayer/salah/fajr/salat/namaz/pray | bukhari:597 muslim:684a tirmidhi:177 | prayer/salat
die/dies/death/dead/died/deceased debt/debts/loan/loans/owe/owes/owing | tirmidhi:1078 muslim:1885a muslim:1886a bukhari:2298 | debt/debts
joke/jokes/joking/laugh/funny/prank/stories lie/lying/lies/fake/false/making_up/made_up/untrue | abudawud:4990 tirmidhi:2315 | laugh
children/kids/sons/siblings/child equal/equally/fair/fairly/favour/favor/favouritism/favoritism/same gift/gifts/treat/treatment/give/giving/between/parents | bukhari:2587 bukhari:2586 muslim:1623a | gift/donated
forced/force/consent/permission/against_her_will/say/refuse marriage/marry/married/nikah woman/girl/daughter/parents/bride/virgin/someone | bukhari:5138 bukhari:5136 abudawud:2096 | marri
toilet/bathroom/washroom/restroom/lavatory enter/entering/dua/say/before/going/supplication | bukhari:142 abudawud:4 tirmidhi:5 | toilet/nature
mawla/master/maula ali | tirmidhi:3713 ibnmajah:121 | mawla/close friend
wants/increase/provision/rizq/long/life/lifespan ties/kinship/relatives/family_ties provision/life/rizq/longer/increase/lifespan/wealth | bukhari:5986 bukhari:5985 | kith/kin
"""

# The same for questions in Arabic. The words are written without their endings and
# without the article; a word of the question counts when it holds one of them.
_LINES_AR = """
جنه تحت اقدام/ارجل/قدم امهات/الام/امك | nasai:3104 | paradise
تراويح ركعات/ركعه/عدد/كم | bukhari:1147 bukhari:2013 malik:6-4 malik:6-5 | raka/rakas/rak
موسيقي/معازف/اغاني/غناء/موسيقا | bukhari:5590 abudawud:4924 ibnmajah:4020 | musical/pipe/instruments
احب زوجات/نساء/ازواج/زوجه نبي/رسول | bukhari:3662 bukhari:4358 | beloved/love
اين الله | muslim:537a abudawud:930 abudawud:3282 | where
كيف/متي مات/توفي/وفاه نبي/رسول | bukhari:4449 bukhari:4442 bukhari:4446 bukhari:4428 | died/death/ailment
حكم/حد/عقوبه/جزاء مرتد/رده | bukhari:6922 bukhari:3017 | religion
نظافه/طهاره/طهور ايمان/شطر/نصف | muslim:223 | half
اعقل/ربط/عقل ناقه/بعير/جمل | tirmidhi:2517 | tie
اعقل توكل | tirmidhi:2517 | tie
طلب علم فريضه/واجب/فرض | ibnmajah:224 | seeking
ثلاث/ثلاثه عمل/عمله انقطع/ينقطع/مات | muslim:1631 | recurring
نوم/نام/نمت عن صلاه/فجر | bukhari:597 muslim:684a tirmidhi:177 | prayer/salat
كم صلاه/صلوات يوم/يوميا | bukhari:46 abudawud:425 bukhari:349 | prayers
تسميه/اسمي مولود/طفل/ابن | tirmidhi:2832 abudawud:2838 | seventh
هجر/خصام/مقاطعه/اهجر اخ/صديق/اخاه/صديقي/مسلم | bukhari:6077 muslim:2560a | three
مفطرات/يفطر/تفطر/مبطلات صيام/صائم/صوم/صايم | abudawud:2380 tirmidhi:720 bukhari:1936 bukhari:1933 | fast
لحيه حكم/حلق/اعفاء/تقصير | bukhari:5892 bukhari:5893 | beard
وشم | bukhari:5937 bukhari:5931 | tattoo
استخاره | bukhari:6382 | istikhara
حبه سوداء | bukhari:5688 bukhari:5687 | black
"""


def _read(lines: str) -> list[tuple[list[list[str]], list[str], list[str]]]:
    out = []
    for line in lines.strip().splitlines():
        words, slugs, check = (x.strip() for x in line.split("|"))
        out.append(([[w.replace("_", " ") for w in g.split("/")] for g in words.split()], slugs.split(), check.split("/")))
    return out


KNOWN, KNOWN_AR = _read(_LINES), _read(_LINES_AR)
_SMALL = frozenset(
    """a an the is are was were be been do does did can could will would shall should may might must i me my we us our you your he him his she her they them their it its of in on at to for from by with
    and or if that this these those there what which who whom whose when where why how as not no so than then about hadith hadiths hadeeth narration quran say says said tell islam islamic muslim
    muslims prophet messenger muhammad allah god pbuh saw s t have has had get got any some all every only also really just please ok meaning mean true
    people person man woman one ones everything anything something already under even still ever way ways allahs prophets among between into upon over after before too very more own""".split()
)


def narrations_known_as(q: str, arabic: bool) -> tuple[list[str], set[str]]:
    """Slugs of the narrations a well-known saying stands for, if `q` is one, and
    the words of the question it was known by."""
    if arabic:
        said = ar_norm(ar_bare(q)).split()
        if len(said) > 9:
            return [], set()  # a pasted text is found by its own words
        holds = lambda w: any(w in x and len(x) - len(w) <= 4 if len(w) > 2 else x in (w, "ال" + w, w + "ي", w + "ه") for x in said)  # noqa: E731
        for groups, slugs, _ in KNOWN_AR:
            if all(any(holds(w) for w in g) for g in groups):
                return slugs, {x for x in said if any(w in x for g in groups for w in g)}
        return [], set()
    text = f" {re.sub(r'[^a-z0-9 ]+', ' ', en_index_text(q))} "
    words = text.split()
    best: tuple[int, list[str], set[str]] = (0, [], set())
    for groups, slugs, _ in KNOWN:
        used: set[str] = set()
        for g in groups:
            hit = next((w for w in g if f" {w} " in text and not set(w.split()) <= used), None)
            if hit is None:
                break
            used |= set(hit.split())
        else:
            left = [w for w in words if w not in used and w not in _SMALL]
            # a long question may say more around it, as long as the saying is much of it
            near = len(left) <= (1 if len(groups) < 2 else 2) or len(used) >= 3 and len(used) >= 0.4 * (len(used) + len(left))
            if near and len(used) > best[0]:
                best = (len(used), slugs, used)
    return best[1:]
