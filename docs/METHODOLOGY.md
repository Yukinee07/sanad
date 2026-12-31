# How the data was put together, and how it was checked

The aim was simple to state: nothing on the site should be there unless a source says it, and every join between sources should be shown to be right.

## Joining the sources

Editions number hadith differently, so a number alone is never trusted. Each Arabic text is reduced to its words, without vowels or honorifics, and cut into runs of three. Two texts match when most of the runs in one occur in the other. Where a narration is repeated in nearly the same words, the copy whose text, chain included, is closest is taken. A match below 72% overlap is discarded, and the entry is shown without a chain.

Some printed editions give a ruling under a number and repeat only the opening words. There the number proposes and the text decides: the ruling is used only if the words printed with it belong to the entry.

| Check | Result |
|---|---|
| Entries matched to a record in the Arabic library | 98.9 to 100% in every collection except al-Adab al-Mufrad (96.5%) |
| Agreement with the separate alignment made by isnad-graph-lab (measured on an earlier build) | 99.35 to 99.83% in five collections |
| Two complete builds from the same sources | identical, row for row |

## Chains

The chains and narrators come from al-Jami' Hadith Knowledge Graph.

* A second dataset, annotated by other people with its own numbering, was compared position by position. Over 61,412 positions the two were consistent 96.5% of the time. Most of the rest is the well known difficulty of telling Sufyan al-Thawri from Sufyan ibn 'Uyayna.
* sunnah.com links the narrators in its texts to the same narrator numbers. Five pages were opened by hand and compared. All five chains had exactly the same people.
* The English translations were made without these chains, so the Companion they name is a check on them. A test compares the two wherever a frequently named Companion is given, about 8,800 entries. Where they differed, each case was read: some were wrong chains, now corrected, and the rest are slips in the English, which the page points out.
* When one library record covers several entries (Sahih Muslim 8a, 8b and so on), a chain is given to an entry only if the compiler's direct teacher is named in that entry's own text, and if one chain ends with a Companion the entry names, those of its neighbours are left out.
* In eight places the library takes a narrator for his namesake or ends a chain wrongly ("Abu Sa'id" read as Sa'd ibn Abi Waqqas). They were found by comparing with the English and corrected by hand (`app/store.py`).
* 312,422 of the library's 715,790 reports have no recorded chain. For 60,763 of them the chain was read from the names in the text by isnad-graph-lab, which measured itself at 95.8% on chains that are recorded. The site says when it shows one of these, and shows no chain for the others.

## Gradings

Every grading belongs to a named scholar. Its group (Sahih, Hasan and so on) is worked out only from that scholar's words, and a test reads all of them again and compares.

### Where they come from

| Collection | Graded by | Source |
|---|---|---|
| Abu Dawud, al-Tirmidhi, al-Nasa'i, Ibn Majah | al-Albani | Published labels, checked against his rulings in the printed editions |
| The same four | Shu'ayb al-Arna'ut | Published labels, checked against his al-Risala editions |
| The same four | Zubair Ali Zai | Published labels, three copies compared |
| Muwatta | Salim al-Hilali | Published gradings |
| Musnad Ahmad | Shu'ayb al-Arna'ut | Mu'assasat al-Risala edition |
| al-Darimi, Abu Ya'la | Husayn Salim Asad | His printed editions |
| al-Adab al-Mufrad | al-Albani | Annotated edition, checked against his two separate books |
| al-Shama'il | al-Albani, Zubair Ali Zai | al-Albani's abridgement, and published labels |
| Mishkat al-Masabih, notes on Riyad al-Salihin | al-Albani | His printed editions |
| Bulugh al-Maram | Samir al-Zuhayri, Maher Yasin al-Fahl | Their printed editions |
| Ibn Hibban | Shu'ayb al-Arna'ut and al-Albani | Mu'assasat al-Risala edition with both comments |
| al-Hakim | al-Dhahabi | His Talkhis, printed with the Mustadrak |
| Ibn Khuzayma | M. M. al-A'zami and al-Albani | Al-A'zami's edition |

Published labels for the four Sunan pass from site to site and pick up mistakes. 23,834 of them were confirmed by the printed editions and 855 were corrected from them.

### The shift test

If verdicts sit on the right hadith, they should agree with an independent source in place, and stop agreeing when they are moved by one.

The first three rows were measured on an earlier build. The others count a pair as agreeing when both accept the narration, both call it weak, or both accept it in part.

| Compared | In place | Moved by one |
|---|---|---|
| al-Adab al-Mufrad: annotated edition and al-Albani's own books | 98.9% | 52% |
| al-Tirmidhi: published labels and al-Albani's own book | 97.8% | 56% |
| Musnad Ahmad: al-Arna'ut and Darussalam, two different graders | 89.5% | 74% |
| Mishkat: al-Albani there, and al-Albani on the narration it was tied to (1,223) | 88.7% | 58% |
| Bulugh al-Maram: al-Zuhayri and al-Fahl, two different graders | 88.2% | 70% |
| al-Tirmidhi: al-Albani and al-Arna'ut, from their printed editions | 88.8% | 70% |
| Ibn Majah: the same two | 87.1% | 67% |
| Abu Dawud: the same two | 84.9% | 71% |
| al-Nasa'i: the same two | 93.1% | 89% |

### Attributions that were rejected

Public datasets credit gradings of the Sunan to four men who edited the printed texts. Measured on this data:

| Credited to | Same ruling as al-Albani |
|---|---|
| 'Abd al-Fattah Abu Ghudda (al-Nasa'i) | 99.2% |
| Ahmad Shakir (al-Tirmidhi) | 98.6% |
| Muhammad Fu'ad 'Abd al-Baqi (Ibn Majah) | 98.2% |
| Muhammad Muhyi al-Din 'Abd al-Hamid (Abu Dawud) | 98.1% |
| *Scholars who graded independently, for comparison* | *66 to 83%* |

The digital edition of Abu Dawud edited by 'Abd al-Hamid still carries the label "al-Albani's ruling" in places. Ahmad Shakir edited only the first two of the five volumes of the al-Tirmidhi edition, yet he is credited with rulings throughout. These labels are al-Albani's, so they are not shown a second time under other names.

Gradings of al-Tirmidhi credited to Bashshar 'Awwad Ma'ruf agree with other scholars only 17 to 22% of the time. They repeat al-Tirmidhi's own remarks. The site reads those remarks from the text and credits al-Tirmidhi.

Darussalam's gradings of the Sunan are the work of Zubair Ali Zai, so there the two labels count as one opinion. They come from different editions, and he changed his mind on some narrations. Both labels are shown. If either calls a narration weak, it is never listed as simply authentic: where the other scholars accept it, it goes under "Scholars differ".

Darussalam's Musnad Ahmad is different. Some of its labels name Ahmad Shakir, and it agrees with al-Arna'ut in 80% of cases, no more than independent scholars do. It is not credited to Zubair Ali Zai.

### Gradings found in the text

In 393 entries of al-Nasa'i, Ibn Majah and al-Tirmidhi the source dataset had left the Darussalam grading standing at the end of the translation, "... in its corners." (Sahih). Those entries were also the ones with no Darussalam grading on record. The grading was moved to its place and the text cleaned. In a few of them the next chapter's heading had been left there too.

### What was not used

The library labels each hadith by the rank of its weakest narrator. By that rule 48 narrations in Sahih al-Bukhari would be weak. It is a calculation, not a scholar's ruling, and it appears nowhere on the site.

### From rulings to groups

The page lists the groups in this order: Sahih, Hasan, Scholars differ, Not graded here, Da'if, Very weak or fabricated. An ungraded narration stands in the middle because nobody in our sources has accepted it and nobody has called it weak.

* Sahih al-Bukhari and Sahih Muslim are in the first group by scholarly agreement. Two kinds of entry are not covered by it: reports al-Bukhari quotes without his full chain (148), and Muslim's introduction. Where an anthology quotes such a report whole or nearly, and its editor graded it there, that ruling is shown with it. The others are listed as not graded, and the page says why.
* If one scholar accepts a narration and another calls it weak, it goes under "Scholars differ".
* A scholar who accepts a narration except for part of it is not counted as accepting all of it. It goes under "Scholars differ" too, with his own words. This applies to 795 rulings.
* If all accept it but differ on the degree, the majority decides, and a tie takes the lower degree.
* A printed note is read for what the scholar himself concludes. What he quotes from others, and the books he cites with "Sahih" in their titles, do not count. "Its narrators are reliable" is not counted as a ruling.

## Texts

* The most widely used open dataset lost sentences from about 4,477 hadith through a programming error. The repaired copy is used here. It was compared with two other copies over some 32,000 entries. Three translations had still lost a passage, and those were restored.
* In 4,653 entries the narration begins in the field meant for the narrator's name. The two are joined, so searches see the whole text.
* In 71 entries the English names a different narrator from the Arabic, in 5 it belongs to another entry, and in 1 it adds something. Each was confirmed against the chain, and the page says so.
* About 1,500 entries, most of them in Sahih Muslim, only say that the narration before them has another chain ("This hadith has been narrated by Zuhri with the same chain of transmitters"). They are kept, with a note and a link, and in search results they stand behind their narration.
* A compiler's remark after a narration ("Malik said: ...", "Abu Dawud said: ...") stays in the full text but is never quoted as part of the hadith. A translator's footnote is shown apart from the text.
* About 3,400 entries, most of them in Sunan al-Darimi, have no English. Where another collection has a translation of the same narration from the same Companion in nearly the same Arabic words, it is shown and named as a translation of that one.

## The same narration

The library groups reports by subject and event. That is wider than what a reader means by "the same hadith": everything told about 'A'isha's Hajj is one group. So within a group two reports are called the same narration only if what they report, leaving the chain aside, is largely the same in its telling words. Two reports from the same Companion need less in common than reports from two Companions, who share words anyway when they speak of one thing. Both limits were set by reading pairs at every level of likeness. The rest of the group is listed as related.

## Search

A question is compared with every narration by meaning (two language models, one of them for all languages) and by its words. For short questions a third model then reads the closest ones; for questions of nine words or more it is left out, because it loses the point of a story. Nothing is written by a model: it only decides which narrations are shown, and the quotations are cut from the texts.

Two lists written by hand help with what models do badly. They only decide what is found first, never how a narration is graded:

* `app/known.py`: about 270 sayings that people know by a phrase the translation words differently ("tie your camel").
* `app/asked.txt`: about 900 questions people often ask, in everyday words, each with the narrations that speak to it. A new question is compared with these by meaning, in any language. The list also holds questions that no narration speaks to (smoking, insurance), so that they are not taken for a similar one that has an answer.

Every line of both was read against the narrations it names, and a test keeps checking that they exist and hold the words they should.

### How well it does

"Wanted" means one of the narrations that the person who wrote the question named as the right answer.

| Questions | Wanted narration first | In the first 3 | In the first 10 | Answer claimed where there is none |
|---|---|---|---|---|
| 56 held back from the first set, asked once | 59% | 80% | 86% | 1 of 7 |
| 80 written blind for a second test, asked once | 31% | 46% | 63% | 0 of 12 |
| The same 80, after the changes they led to | 56% | 65% | 73% | 0 of 12 |
| of these, the 60 in English | 63% | 73% | 80% | 0 of 9 |
| 129 questions used for tuning, by now including the first 56 | 88% | 98% | 98% | 0 of 13 |

The first two rows are the ones to trust, because nothing had been fitted to those questions yet. The second set is hard on purpose. Its writer had seen neither the code nor the lists, and was asked for long, personal questions full of slang, a quarter of them in Arabic, Urdu, French, Turkish and Indonesian ("how did he react when some random guy grabbed him from behind and demanded money"). A question in a few plain words does much better than a story.

When the search is not sure, the page says that it found no clear answer and shows what comes closest. On the second set it claimed an answer to 44% of the questions, and in 83% of those at least one of the narrations it quoted was right.

How much of this is the search's own doing? `uv run python -m tests.baselines` asks plain methods the same questions. One embedding model alone, M3-Embedding, had the wanted narration in the first three for 80% of the first set and 54% of the second. The whole search had 80% and 46% when it was first asked, so in finding narrations it was no better than that one model. On the 20 questions of the second set that are not in English it still is not: both find 8 in the first three, and in the first ten the model finds 12 and the search 10. What the site adds is the order, the named gradings, one entry for all copies, and the honest "no clear answer".

No hadith scholar has reviewed the labels or the lists.


### The language of the question

A visitor chooses Arabic, English, Urdu or Malay before searching. Letters that cannot belong to the chosen language overrule the choice.

**Urdu.** Seven books have an Urdu translation in the open dataset hadith-api. It was made by people; the dataset does not say who. Each text was tied to our entry through the Arabic beside it (33,147 entries), and then checked by meaning against our English: 354 that were far from it, or closer to a neighbouring entry, were taken out. One of them really was the translation of another hadith (Tirmidhi 1906). Of 27 read by hand just inside that line, all were right. 32,793 entries have an Urdu text. A question in Urdu is compared with these texts by meaning and by words, and the reading model reads them. Entries without Urdu are compared through their English.

**Malay and Manglish.** A translation model made in Malaysia (mesolitica/nanot5-base-malaysian-translation-v2.1) puts the question into English, helped by a short list of religious words, and the English search does the rest. The list of common questions is also searched with the words that were typed. Only the question is translated. What the program made of it is shown above the results.

The wanted narration came first / in the first three:

| Questions | before | now |
| --- | --- | --- |
| Urdu, 37 used for tuning | 76% / 86% | 86% / 95% |
| Urdu, 30 held back, asked once | 43% / 57% | 57% / 77% |
| Malay, 12 held back, asked once | 100% / 100% | 75% / 92% |
| Manglish, 8 held back, asked once | 25% / 38% | 38% / 75% |

The Malay row showed that translating alone loses something, so the search with the typed words was added afterwards. Compared again on the core of the search with all the questions, those held back included: Malay 27 of 33 first (24 with the typed words alone), Manglish 19 of 26 (14). Those numbers are no longer blind. The questions are in `tests/gold/urdu.jsonl` and `tests/gold/malay.jsonl`. They are few, and were written by the program's author, so they show a direction more than an exact rate.

## Fatwas

A fatwa is an opinion, so it is kept apart from the narrations: in its own section, outlined and not filled, without a grading, and with one answer from each body before a second from any. Whether two bodies disagree is for the reader to see. The site does not say so by itself, because a program could get that wrong.

### Where they come from

| Body | Fatwas | Whose answers they are |
|---|---|---|
| Islam Q&A (islamqa.info) | 15,834 | Supervised by Shaykh Muhammad Saalih al-Munajjid |
| IslamWeb | 28,987 | A committee headed by Dr. 'Abdullaah al-Faqeeh |
| Dar al-Ifta al-Misriyyah | 1,939 | Egypt's official fatwa body |
| SeekersGuidance | 17,034 | Its scholars, by name |
| Darul Uloom Deoband, India | 44,966, of which 36,600 in Urdu | Its fatwa department, Hanafi |
| Banuri Town, Karachi | 68,830, all in Urdu | The fatwa department of Jamia Uloom-ul-Islamia, Hanafi. Titles and links only |

The texts come through the Islamic Fatwa Q&A Corpus, which is new, so it was compared with the sites themselves. Of 80 fatwas, 20 from each body, 74 agreed with the live page word for word on 30 December 2026. The other six are from IslamWeb, which prints a symbol where the copy spells out "(may Allah be pleased with him)".

Not a word of an answer is changed. Two of the sources had lost their line breaks, so paragraphs are divided again at the ends of sentences, and a test compares the words before and after. The table of contents that Islam Q&A puts above an answer became its headings, and the biography that SeekersGuidance prints below one is shown as a note. The corpus often names the scholar who approved an answer as its author. The author is therefore read from the signature in the answer, and where that is not clear only the body is named. 129 entries were left out: repeats of one address, texts that are not in English, and answers that hold nothing but a closing.

**Deoband.** Its site turns programs away, so its texts could not be compared with it. The English ones were compared with the copy on IslamQA.org: of 8,399 answers found in both, 93% are the same but for the closing line, 4% have no answer in that copy, and 3% differ. The file holds many fatwas twice, and some without an address. One of each is kept, and only if it has an address, so that anyone can look it up. The corpus added 10,312 of these addresses later. 22 of them were compared with the source links that IslamQA.org gives, and all led to the same fatwa. Most dates in the file are the days in August and September 2020 when the site was moved. So the date shown is the Hijri month in the file number ("Fatwa: 1020/1016/L=9/1438"), and where there is none, no date is given. Many pages have no title. Those are listed by the first words of the question.

**Banuri Town.** [Its own page](https://www.banuri.edu.pk/readquestion/144508101251/25-02-2024) says that nobody may publish its fatwas on another website or on social media. Its answers were read once, on this computer, to find the hadith they quote, and were not kept: the built database holds the title, the date, the address and the narrations, and a test makes sure that it holds no more. Of eight answers drawn at random, all eight matched the live page word for word. Once it agrees, one line in `app/fatwas.py` and a new build bring the texts in. `HADITH_ONLY_LINK=deoband,seekers` treats other bodies the same way without building anything.

Nothing is translated by machine, because a wrong word could change a ruling. A question is answered first by the fatwas in its own language, and those in the other one stand below them.

### Which hadith a fatwa cites

In the fatwas in English, a program finds every place where a hadith is quoted, 52,486 of them, together with the books and numbers it gives. Which narration that is gets decided by the words:

* **Numbers are hints.** Islam Q&A publishes most fatwas in Arabic too, where a hadith is quoted in its own words. About three in ten of its al-Bukhari numbers, and one in nine of its Muslim numbers, lead to another narration here, because editions number differently (see below). So a number counts only when the words agree with it.
* **English is compared with English** by closeness in meaning and by shared telling words, with two further signs: whether the same Companion is named, and whether the same things are counted ("three signs" is not "four characteristics"). The Arabic had settled 8,299 citations. Some 2,500 of them were used to fit the weights, and another 2,500 to measure them.
* **Two books should agree.** When al-Bukhari and Muslim are both named, their best matches should be the same narration. If they are not, much more certainty is asked for.
* **One translation can stand in for another.** If only al-Bukhari's translator is recognised, Muslim's entry is found through the Arabic they share.
* **A book that is not named is not claimed.** When the words match but the fatwa does not name that book, the page says so.

That ties 39,251 citations in 18,378 fatwas to 10,823 narrations. The rest are left without a link: remarks about a hadith, narrations from books or parts of books that have no English here, and matches that were not sure enough.

Of 120 links drawn at random and read against both texts, 116 were right. What the others showed was put right, and 60 new ones were drawn: 58 were right, one was a shorter version of the same saying, and one was a neighbouring hadith on the same subject. Those 60 are now a test.

### What the Urdu fatwas quote in Arabic

Deoband and Banuri Town give a hadith in its own words before they explain it, so nothing stands between their text and ours. Every run of three words in an answer is looked up among the runs of the narrations, and the narration that explains a stretch of them is what is quoted there (`pipeline/arabic.py`). What looks like a quotation and is none is kept out:

* **Names.** Only telling words count, and the names of 49,844 narrators are not among them.
* **Phrases** that open any number of reports, such as "he praised Allah and said: O people". A few telling words are enough only if they make up most of the quotation and of the narration.
* **Verses.** What stands in the Qur'an is not counted. The text is that of the [Tanzil Project](https://tanzil.net).
* **Remarks** by al-Tirmidhi and Abu Dawud on a narration.
* **What several narrations share**, such as the call to prayer. Without a book that is named nobody can say which is meant, so there is no link.

The book that the fatwa names decides between copies, and a printed number between two in the same words. If it names Mishkat al-Masabih or another anthology, the link goes to the book the anthology quotes from.

That ties 25,933 quotations in 15,709 fatwas, 13,217 of them from Banuri Town, to 6,387 narrations. Of 80 links drawn at random, 40 from each body, 79 were right and one led to the same saying through another Companion. Of 32 more, drawn where the least of the quotation had been found, 30 were right, one was a close version, and one was a neighbouring report. 109 of these are now a test.

Together, one in five of the 177,590 fatwas is tied to a narration, and 13,604 narrations are cited by at least one.

### Whose numbers do they print?

`uv run python -m pipeline.editions` takes the numbers of two other editions, lined up with the collections here by their Arabic words, and asks of each quotation in Islam Q&A with one printed number and one link whether the number leads to that narration.

| Collection | Quotations | Here | In al-Bugha's edition | In the al-Alamiyyah numbering | In none |
|---|---|---|---|---|---|
| Sahih al-Bukhari | 3,852 | 68.2% | 17.1% | 6.4% | 8.3% |
| Sahih Muslim | 4,546 | 88.3% | | 6.1% | 5.6% |
| Sunan Abi Dawud | 1,360 | 89.9% | | 3.5% | 6.6% |
| Jami' al-Tirmidhi | 1,495 | 84.9% | | 6.0% | 9.1% |
| Sunan al-Nasa'i | 486 | 82.3% | | 7.8% | 9.9% |
| Sunan Ibn Majah | 847 | 90.4% | | 4.4% | 5.2% |

The links were made without knowing either edition. So where a number is right only in one of them, it confirms the link independently: that is the case for 904 of the 1,224 al-Bukhari numbers that miss here, and shuffled narrations would give 0.6%. Of the 320 that fit nowhere, 40 were read: 34 links were right, one was a close version and 5 were wrong, which puts wrong links at about 1% of these quotations. Converting the numbers before matching would repair some of those and could tie part of the 1,195 quotations that print an al-Bukhari number and have no link. That has not been done yet.

### Finding a fatwa

A question is compared with the title of each fatwa and with what its asker wrote. For a short question the title counts more, for a long one the story does. Questions about the faith find something at 0.5 or above, and questions such as "how do I fix my laptop screen" stay below 0.3, so nothing is shown under 0.42. Questions in other languages, and all the fatwas in Urdu, go through a second model that places everything closer together. Its lines were set with 101 questions about the faith and 39 that have nothing to do with it, each asked the way the site asks it, and by reading what lies just above and below each line:

| Asked in | Fatwas in | Questions about the faith reach | Unrelated ones reach at most | Line | Questions about the faith that find one |
|---|---|---|---|---|---|
| Urdu | Urdu | 0.78 to 0.98 | 0.71 | 0.73 | 38 of 38 |
| English | Urdu | 0.52 to 0.88 | 0.65 | 0.655 | 34 of 37 |
| Arabic, French, Turkish, Indonesian | Urdu | 0.54 to 0.86 | 0.66 | 0.67 | 20 of 26 |
| Arabic, French, Turkish, Indonesian | English | 0.58 to 0.89 | 0.67 | 0.69 | 18 of 26 |
| Urdu | English | 0.60 to 0.88 | 0.70 | 0.72 | 33 of 38 |

None of the unrelated questions finds a fatwa. From one language to another the model is less sure: it took cats for dogs, and zakat for the aqiqah. So a hand-written list of 80 subjects in Urdu, Arabic and English (`_SUBJECTS` in `app/glossary.py`) says what a question is about, and a fatwa in the other language is offered only if it names the same thing. Where it does, 0.63 is enough for one in English and 0.60 for one in Urdu. This raised the last row from 22 to 33 of 38. Everyday questions that name such a subject, such as "car insurance quote", do bring the fatwas about it.

A fatwa is also left out when it is more than 0.16 below the best one. Where the best has nearly the very words of the question, it counts as 0.72 (0.90 in the second model). Otherwise it would hide what other bodies answered to the same question.

A single word brings every fatwa with that word in its title, in English and in Urdu. Urdu typed in Latin letters is too unclear to the model, so such a question usually brings no fatwas.

The hadith that the nearest fatwas cite were tried as a help for long, personal questions. They held the wanted narration for fewer than a third of them, so the search for narrations was left as it is.

## Known limits

* The gradings are those we could find in usable form. Other scholars have graded these hadith too.
* Deciding that two reports are the same narration is a judgement about wording. Close cases can fall on either side.
* Names in Latin letters were produced by rule from vowelled Arabic. About 5% of narrators, all rarely met, have only their Arabic name.
* The summary of a narrator's standing is the library's. Their own page lists what individual critics said.
* Questions in languages other than English are understood less well. Urdu, Malay and Manglish have a path of their own (see "The language of the question").
