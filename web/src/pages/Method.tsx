import { Link } from "wouter";
import { useApi, type Stats } from "../api";
import { ENGLISH, t, tongueNow } from "../lang";
import { Grade, num } from "../parts/bits";

export function Method() {
  const s = useApi<Stats>("/api/stats").data;
  return (
    <>
    {tongueNow() !== "en" && (
      <div className="page prose only-english">
        <p className="note">{t("This page is in English only for now.")}</p>
      </div>
    )}
    <article className="page prose" {...ENGLISH}>
      <h1>How it works</h1>
      <p className="lede">
        This site finds hadith and shows where each one comes from. It gives no rulings of its own. Scholars weigh many texts together before they reach one, so take questions of
        practice to someone qualified.
      </p>

      <h2>The order of results</h2>
      <p>Relevance decides whether a narration appears. Its grading decides where. The line beside each group stands for the strength of the chain.</p>
      <dl className="tiers">
        <div>
          <dt>
            <Grade tier={1}>Sahih</Grade>
          </dt>
          <dd>Authentic. Narrations in Sahih al-Bukhari and Sahih Muslim are here because scholars have agreed on those two books. The rest are here because the scholars who graded them say so.</dd>
        </div>
        <div>
          <dt>
            <Grade tier={2}>Hasan</Grade>
          </dt>
          <dd>Good, and accepted as evidence, a step below Sahih.</dd>
        </div>
        <div>
          <dt>
            <Grade tier={3}>Scholars differ</Grade>
          </dt>
          <dd>
            One scholar accepts it and another considers it weak, or one accepts only part of it. We do not choose between them. Open the narration to see who said what.
          </dd>
        </div>
        <div>
          <dt>
            <Grade tier={6}>Not graded here</Grade>
          </dt>
          <dd>
            Our sources hold no scholar's grading. It stands in the middle because nobody in them has accepted it and nobody has called it weak. It may be sound. We would rather say that we
            do not know.
          </dd>
        </div>
        <div>
          <dt>
            <Grade tier={4}>Da'if</Grade>
          </dt>
          <dd>Weak. Its attribution to the Prophet ﷺ is not established.</dd>
        </div>
        <div>
          <dt>
            <Grade tier={5}>Very weak or fabricated</Grade>
          </dt>
          <dd>Shown so you can recognise it. It should not be passed on as the Prophet's words.</dd>
        </div>
      </dl>
      <p>When scholars agree that a narration is acceptable but one says Sahih and another Hasan, the majority decides, and a tie takes the lower of the two.</p>
      <p>
        Al-Bukhari quotes some reports without his full chain to them. The agreement about his book does not cover those, so they are listed by a scholar's own ruling where we have one, and as not
        graded where we do not. The introduction to Sahih Muslim is treated the same way.
      </p>

      <h2>Whose gradings these are</h2>
      <p>No grading on this site was worked out by a computer. Each one belongs to a named scholar:</p>
      <ul>
        <li>
          Al-Albani, Zubair Ali Zai (also published through Darussalam) and Shu'ayb al-Arna'ut, for the Sunan of Abu Dawud, al-Tirmidhi, al-Nasa'i and Ibn Majah. The labels that circulate for the
          first and the last of them were checked against their printed editions, and corrected where they differed.
        </li>
        <li>Salim al-Hilali, for the Muwatta of Malik.</li>
        <li>Shu'ayb al-Arna'ut, for Musnad Ahmad and, together with al-Albani, for Sahih Ibn Hibban.</li>
        <li>Husayn Salim Asad, for Sunan al-Darimi and Musnad Abi Ya'la.</li>
        <li>Al-Albani, for al-Adab al-Mufrad, Mishkat al-Masabih, al-Shama'il and his notes on Riyad al-Salihin.</li>
        <li>Samir al-Zuhayri and Maher Yasin al-Fahl, for Bulugh al-Maram.</li>
        <li>Al-Dhahabi, for al-Hakim's Mustadrak, and Muhammad Mustafa al-A'zami, for Sahih Ibn Khuzayma.</li>
        <li>Al-Tirmidhi's own remarks, quoted from the text of his book.</li>
      </ul>
      <p>Where we have the scholar's Arabic words, they stand beside the grading, so you can check how we read them.</p>

      <h2>Gradings we left out</h2>
      <p>
        Widely copied datasets also credit gradings of the four Sunan to Ahmad Shakir, Muhammad Fu'ad 'Abd al-Baqi, Muhammad Muhyi al-Din 'Abd al-Hamid and 'Abd al-Fattah Abu
        Ghudda. We compared them. They match al-Albani's in 98 to 99 cases out of 100, while scholars who graded independently match each other in 66 to 83. These men edited the
        printed texts, and al-Albani's rulings were added to digital copies of their editions later. Counting them would have given one scholar two votes, so they are not shown.
      </p>
      <p>
        The same datasets credit Bashshar 'Awwad Ma'ruf with gradings of al-Tirmidhi that are really al-Tirmidhi's own words. We take those from the text and put his name to them.
      </p>
      <p>
        The Arabic library also carries an automatic assessment of each chain, worked out from the ranks of its narrators. It calls some narrations in Sahih al-Bukhari weak. That is not how
        scholars grade a hadith, so we do not show it.
      </p>

      <h2>Chains and narrators</h2>
      <p>
        {s ? `The library records ${num(s.chains)} chains and ${num(s.narrators)} narrators. ` : ""}
        Every entry was matched to its chain by comparing the Arabic text, never by number, because editions number differently. Where the match was not clear, no chain is shown. The colour of a
        narrator is the library's summary of what the critics said, and the narrator's own page gives their statements.
      </p>
      <p>
        Many reports in the wider library have no recorded chain. For some of them the names were read from the text by a program. The page says so when that is the case.
      </p>
      <p>Names in Latin letters follow the vowels used for that name across the library. The Arabic is always there to check against.</p>

      <h2>How a question is answered</h2>
      <p>
        The search compares your question with the narrations by meaning and by wording, in English and in Arabic. The answer at the top is made of exact quotations from authentic or good
        narrations. If none of them answers the question clearly, the page says so. If the narration closest to your words is a weak or disputed one, the page tells you that first.
      </p>
      <p>
        Two lists written by hand help it: sayings that people know by another wording, and questions that people often ask. Each line was read against the narrations it points to. The lists only
        decide what is found first, never how a narration is graded.
      </p>

      <h2>Fatwas</h2>
      <p>
        A fatwa is a scholar's answer to someone who asked how to act. It is an opinion, so it stands apart from the narrations, carries no grading, and is not ranked against another. The{" "}
        <Link href="/fatwas">six bodies</Link> here do not always agree. You see one answer from each of them first, in the words they published. Those in the language of your question come first, and
        nothing is translated by machine, because a wrong word could change a ruling.
      </p>
      <p>
        Where a fatwa quotes a hadith, the quotation is marked and tied to the narration in our collections, with its grading. It is recognised by its words. The number a fatwa prints is only a hint,
        since editions number differently. If the fatwa does not name the book, the page says so. Of 140 links drawn at random and read against both texts, 137 were right.
      </p>
      <p>
        Banuri Town <a href="https://www.banuri.edu.pk/readquestion/144508101251/25-02-2024">does not allow</a> its fatwas to be published on other sites. So only their titles are here, with the hadith
        they quote, and each opens on its own site.
      </p>

      <h2>Know the limits</h2>
      <ul>
        <li>The English comes from published translations and has the occasional slip. Where we know the English and Arabic disagree, the page says so.</li>
        <li>
          Only part of Musnad Ahmad is in English. Sunan al-Darimi and the wider library are in Arabic only. Where another collection has a translation of the same narration, we show that one and
          say where it is from.
        </li>
        <li>Questions in English are understood best, Arabic next. In other languages more is missed.</li>
        <li>No scholar has reviewed this site. The gradings are the scholars', but the joining of sources and the choice of quotations are ours.</li>
        <li>Fatwas are in English and Urdu. About one in five could be tied to a narration. Most of the rest quote none, or one we could not place with certainty.</li>
        <li>Anthologies such as Riyad al-Salihin quote from older books. We point to the original where we could match it.</li>
        <li>A search can miss things. Finding nothing here does not mean that nothing exists.</li>
      </ul>

      <h2>Sources and thanks</h2>
      <ul>
        <li>Translations and Arabic texts of the collections: published translations as gathered by sunnah.com, through the open datasets Hadith-JSON-Engine, hadith-api and open-hadith-data.</li>
        <li>
          Urdu translations of seven books: the open dataset <a href="https://github.com/fawazahmed0/hadith-api">hadith-api</a>, which does not name the translators. Each was matched to its entry by the Arabic
          beside it. They were made by people, not by a program.
        </li>
        <li>
          Questions in Malay and Manglish are put into English by a program from Malaysia, <a href="https://huggingface.co/mesolitica/nanot5-base-malaysian-translation-v2.1">Mesolitica's translation model</a>. It
          translates only the question, never a hadith or a fatwa, and the results page shows what it made of it.
        </li>
        <li>
          Arabic library, chains, narrators and critics: <a href="https://huggingface.co/datasets/emadjumaah/hadith-kg">al-Jami' Hadith Knowledge Graph</a> by Emad Jumaah, CC BY 4.0. Chains read
          from the text: <a href="https://github.com/larsbx/isnad-graph-lab">isnad-graph-lab</a>, CC BY 4.0.
        </li>
        <li>
          Printed editions with gradings: <a href="https://github.com/OpenITI">OpenITI</a>, CC BY-NC-SA 4.0, and <a href="https://shamela.ws">al-Maktaba al-Shamela</a>. Rulings on Musnad Ahmad:{" "}
          <a href="https://github.com/R3GENESI5/Itqan">Itqan</a>.
        </li>
        <li>
          Explanations: <a href="https://hadeethenc.com">HadeethEnc.com</a>, reproduced unchanged.
        </li>
        <li>Chapter headings: the LK Hadith Corpus, Leeds University and King Saud University.</li>
        <li>
          Fatwas: <a href="https://github.com/yasinULLAH/Islamic-Fatwa-QA-Corpus">Islamic Fatwa Q&A Corpus</a>, compilation CC BY-NC-SA 4.0, for free use only. The texts are © Islam Q&A, IslamWeb, Dar
          al-Ifta al-Misriyyah, SeekersGuidance and Darul Uloom Deoband. Verses of the Qur'an in them are recognised with the text of the <a href="https://tanzil.net">Tanzil Project</a>. <bdi lang="ar" className="ar-inline">اللهم صلِّ على محمدٍ وعلى آل محمد</bdi>
        </li>
      </ul>
    </article>
    </>
  );
}
