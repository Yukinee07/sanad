# Sanad: search the hadith

**Use it at [sanad.yusufyunus.com](https://sanad.yusufyunus.com).**

Ask a question in plain words and read what the hadith say, the most authentic first. Every narration shows who graded it, who it came from, and the chain of people who passed it on. Beside them stand 177,590 fatwas from six bodies, tied to the hadith they cite.

## Run it

You need [uv](https://docs.astral.sh/uv/) and [Node.js](https://nodejs.org) 20 or later.

On Windows, double-click `start.cmd`. Anywhere else:

```
npm --prefix web install
npm --prefix web run build
uv run python -m app
```

The data has to be there first: see [Build the data](#build-the-data-again) below. It is not part of this repository, because most of the texts belong to others.

The site opens at http://localhost:8000. Loading takes about ten seconds and uses 3 to 5 GB of memory. No graphics card is needed.

`uv run python -m app --host 0.0.0.0` lets other devices on your network open it.

## What it does

* Searches 51,421 entries from 17 collections by meaning and by wording. You choose Arabic, English, Urdu or Malay (Manglish too), and the search reads the question in that language. The menus, buttons and messages follow, from right to left for Arabic and Urdu. Seven of the books can be read in Urdu.
* Orders results by authenticity: Sahih, Hasan, scholars differ, not graded, Da'if, very weak or fabricated.
* Answers with exact quotations from the narrations. Short ones are quoted whole, and longer ones with the sentences around them.
* Says so when nothing in the collections answers the question, and when the narration closest to the question is a weak or disputed one.
* Opens a hadith by its reference ("muslim 2564", "صحيح البخاري 1"), finds a pasted narration, and searches one collection when asked ("hadith in Bukhari about prayer").
* Draws the chain of narrators for a hadith, or every route the narration took through the six books, the nine books or the whole library.
* Shows the same narration in other collections, a scholarly explanation where HadeethEnc.com has one, and a page for each narrator.
* Keeps an Arabic library of 715,790 reports from 425 books behind the collections.
* Shows what scholars answered when they were asked the same: fatwas from Islam Q&A, IslamWeb, Dar al-Ifta (Egypt), SeekersGuidance, Darul Uloom Deoband and Banuri Town (Karachi), in English and Urdu, one from each body first. They stand apart from the hadith, word for word, and are never graded or ranked against each other.
* Marks every hadith that a fatwa quotes and links it to the narration, with its grading. Each narration in turn lists the fatwas that cite it.

## How good is the search?

On 56 everyday questions kept back until the end, the narration a knowledgeable person would want was among the first three results for 80%. On a second set, long personal stories full of slang and in six languages, that was 46% at first and 65% after the changes it led to. It claimed an answer to 1 of the 19 questions that have none, and to none after that was put right. A question in a few plain words works best. [The details](docs/METHODOLOGY.md#how-well-it-does).

## How the data was checked

See [docs/METHODOLOGY.md](docs/METHODOLOGY.md) for the full account, with the measurements. In short:

* Sources are joined by comparing Arabic text. A hadith number alone is never trusted.
* Gradings are copied from named scholars, with their Arabic words where we have them. None is computed.
* Labels that circulate for al-Albani and Shu'ayb al-Arna'ut were checked against their printed editions: 23,834 confirmed, 855 corrected.
* Several gradings in the public datasets are credited to the wrong person. Those are left out, and the reasons are written down.
* A hadith quoted in a fatwa is recognised by its words, not by the number printed beside it. Of 60 such links drawn at random and read, 58 were right.

## Optional: summaries by Claude

Off by default. When it is on, a button under the answer asks Claude to summarise the narrations found. Each sentence must come with a quotation, and any quotation that is not in the narration word for word is discarded before it is shown.

```
ant auth login        # or set ANTHROPIC_API_KEY, ant CLI: https://platform.claude.com/docs/en/cli-sdks-libraries/cli/quickstart
set HADITH_LLM=on     # PowerShell: $env:HADITH_LLM = "on"
uv run python -m app
```

This sends the question and the narrations found to Anthropic, and usage is billed to that account. `HADITH_MODEL` chooses another model. The default, Claude Opus 5.6, needs 30-day data retention.

## Tests

```
uv run pytest
```

Two reports print measurements that the methodology page quotes: `uv run python -m tests.baselines` (plain search methods on the same questions) and `uv run python -m pipeline.editions` (whose numbers the fatwas print).

Stop the site first if memory is short: the tests load the search engine too.

* `tests/test_data.py` checks the built data: gradings against the scholars' words, chains against the Companions the translations name, links, vectors and known narrations.
* `tests/test_verdicts.py` pins how scholars' wording is read.
* `tests/test_fatwas.py` checks that fatwas are shown as published, that questions in Urdu and other languages find them, that unrelated questions do not, and 172 links that were read by hand (63 from quotations in English, 109 in Arabic).
* `tests/test_search.py` measures the search on questions written by someone who had not seen it.
* `tests/test_api.py` and `tests/test_llm.py` check the server and the optional summaries.

## Build the data again

```
uv run python -m pipeline
```

This downloads about 4.1 GB, the texts and the models. The first run takes four to five hours on a laptop, nearly all of it turning texts into vectors. Later runs only compute what changed and take a few minutes. Each step can also be run alone, for example `uv run python -m pipeline.build_core`. Stop the site first, because it keeps the databases open.

The program that reads Malay is made once (about 1 GB to download, 0.5 GB to keep). Without it everything else works, and Malay is searched as it is typed:

```
uvx --from ctranslate2 --with torch --with transformers ct2-transformers-converter --model mesolitica/nanot5-base-malaysian-translation-v2.1 --output_dir data/models/malay --quantization float16 --copy_files tokenizer.json
```

Two files in `app/` are written by hand and can be extended: `known.py` (well-known sayings) and `asked.txt` (questions people often ask). `tests/test_data.py` checks every line of both.

## Layout

```
app/        the server: search, answers, narration pages
pipeline/   builds data/build from data/raw
web/        the interface (React)
deploy/     puts the site on the web in two halves, see deploy/README.md
tests/      tests, and the hand-labelled questions in tests/gold
data/       sources, built databases and models (not in version control)
```

## Before you publish this site

The texts come from many hands, and not all of them may be republished freely.

* **English translations.** They reached the open datasets from sunnah.com, which [does not permit](https://sunnah.com/about) scraping or reproducing whole collections on other websites. The translators and publishers hold the rights. For a public site, ask sunnah.com for an [API key](https://sunnah.com/developers) or permission first.
* **OpenITI texts** (many of the printed gradings) are CC BY-NC-SA 4.0: not for commercial use. The others come from al-Maktaba al-Shamela. The rulings are the work of modern editors, so ask before you republish them in bulk.
* **Fatwas.** They come through the [Islamic Fatwa Q&A Corpus](https://github.com/yasinULLAH/Islamic-Fatwa-QA-Corpus), whose compilation is CC BY-NC-SA 4.0: not for commercial use, and no paid apps. The texts belong to the bodies that gave them. Islam Q&A [forbids commercial use](https://islamqa.info/en/terms), IslamWeb [allows free use with its name](https://www.islamweb.net/en/fatwa/379009/islwmweb-material-is-copyrighted), and Dar al-Ifta and SeekersGuidance reserve all rights. Darul Uloom Deoband states no terms for reuse that we could find. Banuri Town [forbids](https://www.banuri.edu.pk/readquestion/144508101251/25-02-2024) publishing its fatwas anywhere else, so only their titles and links are here. Sharing this code is fine, because the texts are downloaded by whoever runs it and are not part of it. For a public site, ask the bodies first. Until they answer, `HADITH_ONLY_LINK=deoband,daralifta,seekers` shows titles and links for them too.
* **HadeethEnc.com** explanations may be reused if they are unchanged and credited where they appear, as they are here.
* **The Arabic library** and **isnad-graph-lab** are CC BY 4.0: credit them, as the "How it works" page does.
* **The Qur'an text** that tells a verse from a hadith is that of the [Tanzil Project](https://tanzil.net), CC BY 3.0. It has to stay unchanged and credited.

## License

The code is under the [MIT license](LICENSE): use it, change it and share it, as long as the notice stays with it. The license covers the code in this repository only. The hadith texts, translations, gradings, explanations and fatwas belong to others, are not in this repository, and keep the terms listed above. The same goes for the models the code downloads, one of which, the translator for Malay, states no license.
