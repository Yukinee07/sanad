import { useState } from "react";
import { Link, useLocation, useSearch } from "wouter";
import { useApi, type BookPage, type Collection, type LibraryHadith, type Narrator as N, type Person, type Stats } from "../api";
import { ENGLISH, ref, rtl, said as say, stop, t, tx } from "../lang";
import { Arabic, Grade, Linked, Trouble, Waiting, num, personName, plural, year } from "../parts/bits";
import { Item } from "../parts/Item";
import { Legend, Tree } from "../parts/Tree";
import { CollectionList } from "./Home";

export function Narrator({ id }: { id: string }) {
  const { data: n, error, retry } = useApi<N>(`/api/narrator/${id}`);
  const [allSaid, setAllSaid] = useState(false);
  if (error) return <Trouble error={error} retry={retry} />;
  if (!n) return <Waiting what={t("Opening the narrator")} />;
  const facts: [string, React.ReactNode][] = [
    ["Standing", <>{!(rtl() && n.rank_ar) && say(n.rank)}{n.rank_ar && <bdi lang="ar" className="ar-inline"> {n.rank_ar}</bdi>}</>],
    ["Born", n.birth && year(n.birth)],
    ["Died", n.death && <>{year(n.death)}{n.died_in && <>, <bdi lang="ar">{n.died_in}</bdi></>}</>],
    ["Lived in", n.lived && <bdi lang="ar">{n.lived}</bdi>],
    ["Reports", !!n.n && t("In the chains of {n} reports in the library", { n: num(n.n) })],
    ["Take care", (n.tadlis || n.ikhtilat) && [n.tadlis && t("Known to report without always naming who told him directly (tadlis)"), n.ikhtilat && t("His memory is said to have weakened later in life (ikhtilat)")].filter(Boolean).join(`${stop()} `) + stop()],
  ];
  const said = allSaid ? n.said : n.said.slice(0, 8);
  return (
    <article className="page">
      <header className="title person-title">
        <h1>{personName(n)}</h1>
        {!rtl() && (
          <bdi lang="ar" className="ar-title">
            {n.ar}
          </bdi>
        )}
      </header>
      {(n.full || n.alt) && (
        <p className="soft">
          {n.full && n.full !== n.name && <>{tx("In full: {name}.", { name: <bdi>{n.full}</bdi> })} </>}
          {n.alt && <>{tx("Also written {name}.", { name: <bdi>{n.alt}</bdi> })}</>}
        </p>
      )}
      <dl className="facts">
        {facts.map(([k, v]) => v && (
          <div key={k}>
            <dt>{t(k)}</dt>
            <dd>{v}</dd>
          </div>
        ))}
        <div>
          <dt>{t("Lineage")}</dt>
          <dd>
            <bdi lang="ar">{n.full_ar}</bdi>
          </dd>
        </div>
      </dl>

      {n.said.length > 0 && (
        <section className="block">
          <h2>{t("What the critics said")}</h2>
          <p className="soft">{t("Statements by scholars of narrators, in their own Arabic words.")}</p>
          <ul className="said" dir="rtl" lang="ar">
            {said.map((s, i) => (
              <li key={i}>
                <strong>
                  {s.critic}
                  {s.died ? ` (ت ${s.died})` : ""}
                </strong>
                <span>{s.ar}</span>
              </li>
            ))}
          </ul>
          {n.said.length > said.length && (
            <button className="btn quiet" onClick={() => setAllSaid(true)}>
              {t("Show all {n}", { n: n.said.length })}
            </button>
          )}
        </section>
      )}
      <Legend bands={new Set([...n.teachers, ...n.students].map((p) => p.band))} />
      <div className="two">
        <People title={t("Learned from")} list={n.teachers} total={n.n_teachers} />
        <People title={t("Taught")} list={n.students} total={n.n_students} />
      </div>
      {n.examples.length > 0 && (
        <section className="block">
          <h2>{t("Narrations through {who}", { who: personName(n) })}</h2>
          {n.examples.map((c) => (
            <Item key={c.slug} card={c} />
          ))}
        </section>
      )}
    </article>
  );
}

function People({ title, list, total }: { title: string; list: (Person & { shared: number })[]; total: number }) {
  if (!list.length) return null;
  return (
    <section className="block">
      <h2>{title}</h2>
      <p className="soft">{t("{n}, by the number of reports they share.", { n: list.length < total ? t("The {n} most frequent of {all}", { n: list.length, all: num(total) }) : plural(total, "person", "people") })}</p>
      <ul className="people">
        {list.map((p) => (
          <li key={p.id} className={`b-${p.band}`}>
            <Link href={`/narrator/${p.id}`}>{personName(p)}</Link>
            <span className="soft">{num(p.shared)}</span>
          </li>
        ))}
      </ul>
    </section>
  );
}

export function LibraryPage({ id }: { id: string }) {
  const { data: h, error, retry } = useApi<LibraryHadith>(`/api/library/${id}`);
  if (error) return <Trouble error={error} retry={retry} />;
  if (!h) return <Waiting what={t("Opening the report")} />;
  return (
    <article className="page hadith">
      <header className="title">
        <h1>
          <bdi lang="ar">{h.book}</bdi>
          {t(", no. {n}", { n: h.no })}
        </h1>
        <Grade tier={h.verdict.tier}>{h.verdict.name}</Grade>
      </header>
      <p className="soft">
        <bdi lang="ar">{h.author}</bdi>
        {h.died ? t(", died {year}", { year: year(h.died) }) : ""}
        {stop()} {h.type_name && `${t(h.type_name[0])}${stop()} `}
        {t("This report is from the Arabic library and has not been translated.")}
      </p>
      <Arabic className="reading solo">
        {h.isnad.length > 0 && (
          <span className="isnad">
            <Linked segs={h.isnad} />
          </span>
        )}
        <Linked segs={h.matn} />
      </Arabic>
      {h.core && (
        <p>
          {tx("This is the library's copy of {link}. Its grading, chain and translation are shown there.", { link: <Link href={`/hadith/${h.core.slug}`}>{ref(h.core.label)}</Link> })}
        </p>
      )}
      <section className="block">
        <h2>{t("How it is graded")}</h2>
        {h.graders.length ? (
          <table className="grades">
            <thead>
              <tr>
                <th scope="col">{t("Scholar")}</th>
                <th scope="col">{t("Their words")}</th>
                <th scope="col" className="wide">{t("Printed in")}</th>
              </tr>
            </thead>
            <tbody>
              {h.graders.map((g, i) => (
                <tr key={i}>
                  <th scope="row">{t(g.by)}</th>
                  <td>
                    <bdi lang="ar" className="ar-inline">{g.ar}</bdi>
                  </td>
                  <td className="wide soft">{g.edition}</td>
                </tr>
              ))}
            </tbody>
          </table>
        ) : h.core ? (
          <p>
            <Grade tier={h.verdict.tier}>{h.verdict.name}</Grade>
            {tx(", as {link}.", { link: <Link href={`/hadith/${h.core.slug}`}>{ref(h.core.label)}</Link> })}
          </p>
        ) : h.verdict.tier === 1 ? (
          <p>{t("It is in one of the two Sahihs, whose narrations scholars have accepted as authentic.")}</p>
        ) : (
          <p>{t("None of our sources records a scholar's grading for this report, so we cannot say how sound it is.")}</p>
        )}
      </section>
      {h.same.length > 0 && (
        <section className="block">
          <h2>{t("Translated versions of the same narration")}</h2>
          <ul className="versions">
            {h.same.slice(0, 5).map((s) => (
              <li key={s.slug}>
                <p className="ref">
                  <Link href={`/hadith/${s.slug}`}>{ref(s.label)}</Link>
                  <Grade tier={s.tier}>{s.grade}</Grade>
                </p>
                {s.en && <p {...ENGLISH}>{s.en.length > 320 ? `${s.en.slice(0, 320).replace(/\s\S*$/, "")} …` : s.en}</p>}
              </li>
            ))}
          </ul>
        </section>
      )}
      {h.tree && (
        <section className="block chain">
          <h2>{t("Who passed it on")}</h2>
          {h.tree_how !== "recorded" && <p className="soft">{t("The library has no recorded chain here, so this one was read from the names in the text.")}</p>}
          <Tree data={h.tree} label="Chain of narrators" />
        </section>
      )}
    </article>
  );
}

export function Collections() {
  const { data, error, retry } = useApi<{ collections: Collection[]; stats: Stats }>("/api/collections");
  if (error) return <Trouble error={error} retry={retry} />;
  return (
    <div className="page">
      <h1>{t("The collections")}</h1>
      <p className="lede">{t("Each bar shows how a collection's narrations are graded.")}</p>
      {data ? <CollectionList items={data.collections} /> : <Waiting what={t("Loading the collections")} />}
    </div>
  );
}

type Books = Omit<Collection, "tiers"> & { author_ar: string; books: { no: number; en: string; ar: string; n: number }[] };

export function CollectionPage({ cid }: { cid: string }) {
  const { data: c, error, retry } = useApi<Books>(`/api/collections/${cid}`);
  if (error) return <Trouble error={error} retry={retry} />;
  if (!c) return <Waiting what={t("Opening the collection")} />;
  return (
    <div className="page">
      <nav className="trail" aria-label={t("Where this is")}>
        <Link href="/collections">{t("Collections")}</Link>
      </nav>
      <header className="title person-title">
        <h1>{ref(c.name_en)}</h1>
        {!rtl() && <bdi lang="ar" className="ar-title">{c.name_ar}</bdi>}
      </header>
      <p className="soft">
        {t(c.author_en)}
        {c.died_ah ? t(", died {year}", { year: year(c.died_ah) }) : ""}
        {stop()} {plural(c.n, "entry", "entries")}
        {c.n_en === 0 ? t(", in Arabic only") : c.n_en < c.n ? t(", {n} with English", { n: num(c.n_en) }) : ""}
        {stop()}
      </p>
      <ul className="booklist">
        {c.books.map((b) => (
          <li key={b.no}>
            <Link href={`/collections/${c.id}/${b.no}`}>{(rtl() && b.ar) || b.en || t("Book {n}", { n: b.no })}</Link>
            {!(rtl() && b.ar) && <bdi lang="ar">{b.ar}</bdi>}
            <span className="soft">{num(b.n)}</span>
          </li>
        ))}
      </ul>
    </div>
  );
}

export function BookView({ cid, book }: { cid: string; book: string }) {
  const page = Math.max(1, Number(new URLSearchParams(useSearch()).get("page")) || 1);
  const [, go] = useLocation();
  const { data: b, error, retry } = useApi<BookPage>(`/api/collections/${cid}/${book}?offset=${(page - 1) * 20}&limit=20`);
  if (error) return <Trouble error={error} retry={retry} />;
  if (!b) return <Waiting what={t("Opening the book")} />;
  const last = Math.ceil(b.count / 20);
  return (
    <div className="page">
      <nav className="trail" aria-label={t("Where this is")}>
        <Link href="/collections">{t("Collections")}</Link>
        <Link href={`/collections/${cid}`}>{ref(b.coll_name)}</Link>
      </nav>
      <header className="title person-title">
        <h1>{(rtl() && b.ar) || b.en || t("Book {n}", { n: b.book })}</h1>
        {!rtl() && <bdi lang="ar" className="ar-title">{b.ar}</bdi>}
      </header>
      <p className="soft">{t("{n}, in the order of the book.", { n: plural(b.count, "entry", "entries") })}</p>
      <div className="plain-list">
        {b.items.map((c) => (
          <Item key={c.slug} card={c} />
        ))}
      </div>
      {last > 1 && (
        <nav className="pager" aria-label={t("Pages")}>
          {page > 1 ? <Link href={`/collections/${cid}/${book}?page=${page - 1}`}>{t("Previous page")}</Link> : <span />}
          <label>
            {t("Page")}{" "}
            <select value={page} onChange={(e) => go(`/collections/${cid}/${book}?page=${e.target.value}`)}>
              {Array.from({ length: last }, (_, i) => (
                <option key={i} value={i + 1}>
                  {i + 1}
                </option>
              ))}
            </select>{" "}
            {t("of {n}", { n: last })}
          </label>
          {page < last ? <Link href={`/collections/${cid}/${book}?page=${page + 1}`}>{t("Next page")}</Link> : <span />}
        </nav>
      )}
    </div>
  );
}
