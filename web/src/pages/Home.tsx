import { Link } from "wouter";
import { useApi, type Collection, type Hadith, type Stats } from "../api";
import { ref, rtl, t } from "../lang";
import { Trouble, Waiting, num, personName, plural } from "../parts/bits";
import { SearchBox } from "../parts/SearchBox";
import { useTongue } from "../parts/tongue";
import { EXAMPLES } from "../site";

export function Home() {
  const { data, error, retry } = useApi<{ collections: Collection[]; stats: Stats }>("/api/collections");
  const tongue = useTongue() ?? "en";
  const first = useApi<Hadith>("/api/hadith/bukhari:1").data;
  const chain = first?.tree ? [...first.tree.nodes].sort((a, b) => a.depth - b.depth) : [];
  return (
    <>
      <section className="hero">
        <div className="ask">
          <h1>{t("Ask, and read what the hadith say")}</h1>
          <p className="lede">{t("You get the narrations themselves, the most authentic first, with the scholars who graded each one and the people who passed it on. Fatwas on the same question stand apart from them.")}</p>
          <SearchBox big focus />
          <ul className="examples" aria-label={t("Examples to try")}>
            {EXAMPLES[tongue].map((e) => (
              <li key={e}>
                <Link href={`/search?q=${encodeURIComponent(e)}&lang=${tongue}`} dir="auto" lang={/[a-z]/i.test(e) && tongue !== "ms" ? "en" : tongue} className={tongue === "ur" && !/[a-z]/i.test(e) ? "ur" : undefined}>
                  {e}
                </Link>
              </li>
            ))}
          </ul>
        </div>
        <Link href="/hadith/bukhari:1" className="opening" aria-label={t("Open Sahih al-Bukhari 1: actions are judged by intentions")}>
          <ol>
            {chain.map((n, i) => (
              <li key={n.id} className={i === 0 ? "source" : ""} style={{ "--i": i } as React.CSSProperties}>
                <span>{personName(n)}</span>
                {n.death && <small>{t("died {year}", { year: t("{ah} AH", { ah: n.death }) })}</small>}
              </li>
            ))}
          </ol>
          {first && (
            <p>{t("How the first hadith in Sahih al-Bukhari reached its book, seven people from the Prophet ﷺ to the page.")}</p>
          )}
        </Link>
      </section>

      <section className="shelf">
        <h2>{t("The collections")}</h2>
        {data && (
          <p className="lede">
            {t("{n} entries in {c} collections, {en} of them in English. Behind them is an Arabic library of {l} reports from {b} books, used to trace every route a narration took.", {
              n: num(data.stats.entries), c: data.stats.collections, en: num(data.stats.english), l: num(data.stats.library), b: data.stats.library_books,
            })}
          </p>
        )}
        {!data && !error && <Waiting what={t("Opening the collections")} />}
        {error ? <Trouble error={error} retry={retry} inline /> : <CollectionList items={data?.collections ?? []} />}
      </section>
    </>
  );
}

const TIER = ["", "Sahih", "Hasan", "Scholars differ", "Da'if", "Very weak or fabricated", "Not graded here"];
const SHELVES = [1, 2, 3, 6, 4, 5]; // the order used on the results page

export function CollectionList({ items }: { items: Collection[] }) {
  return (
    <>
    {items.length > 0 && (
      <ul className="key" aria-label={t("What the bars mean")}>
        {SHELVES.map((k) => (
          <li key={k}>
            <i className={`g${k}`} />
            {t(TIER[k])}
          </li>
        ))}
      </ul>
    )}
    <ul className="colls">
      {items.map((c) => {
        const parts = SHELVES.map((k) => ({ k, n: c.tiers[k] ?? 0 })).filter((p) => p.n);
        return (
          <li key={c.id}>
            <Link href={`/collections/${c.id}`} className="coll-name">
              {ref(c.name_en)}
            </Link>
            {!rtl() && (
              <bdi lang="ar" className="coll-ar">
                {c.name_ar}
              </bdi>
            )}
            <span className="soft">
              {t(c.author_en)}
              {c.died_ah ? t(", died {year}", { year: t("{ah} AH", { ah: c.died_ah }) }) : ""}
            </span>
            <span className="coll-n">
              {plural(c.n, "entry", "entries")}
              {c.n_en === 0 && t(", Arabic only")}
            </span>
            <span className="bar" role="img" aria-label={parts.map((p) => `${t(TIER[p.k])} ${num(p.n)}`).join(", ")}>
              {parts.map((p) => (
                <i key={p.k} className={`g${p.k}`} style={{ flexGrow: p.n }} title={`${t(TIER[p.k])}: ${num(p.n)}`} />
              ))}
            </span>
          </li>
        );
      })}
    </ul>
    </>
  );
}
