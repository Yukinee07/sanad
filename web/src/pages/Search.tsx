import { useEffect, useRef, useState } from "react";
import { Link, useLocation, useSearch } from "wouter";
import {
  get, useApi, useKept,
  type Card, type Collection, type FatwaCard, type Fatwas, type LibraryCard, type SearchResult, type SummaryResult, type TierBlock,
} from "../api";
import { ENGLISH, ref, rtl, said, stop, t, tongueNow, tx } from "../lang";
import { Arabic, Grade, KIND, Teller, Trouble, Waiting, num, opening, plural } from "../parts/bits";
import { FatwaItem, TONGUE } from "../parts/Fatwa";
import { Fold, Item, LibraryItem } from "../parts/Item";
import { useMore } from "../parts/more";
import { Urdu, choose, useTongue, type Tongue } from "../parts/tongue";

const TERM = /^\W*(what|meaning|define|definition)\b.*\b(sahih|hasan|da.?if|isnad|sanad|matn|mawquf|marfu.?|mawdu.?|mutawatir|gharib|mursal|qudsi|hadiths?)\b/i;
/** Someone who asks about this may be asking about themselves. */
const AT_RISK = /suicid|kill(ing)? (my|him|her|your|one)self|end(ing)? my (own )?life|(want|wish|feel like) (to die|dying|i (was|were) dead)|انتحار|المنتحر|أن أموت|خودکشی|intihar|bunuh diri/i;

/** The question and its language, as the engine takes them. */
const asks = (q: string, tongue: Tongue | null) => `q=${encodeURIComponent(q)}${tongue ? `&tongue=${tongue}` : ""}`;

export function Search() {
  const params = new URLSearchParams(useSearch());
  const [, go] = useLocation();
  const q = params.get("q")?.trim() ?? "";
  const coll = params.get("coll") ?? "";
  const prophetic = params.get("prophetic") === "1";
  const [asked, setAsked] = useState<string | null>(null); // "1", "0", or as the language has it
  const tongue = useTongue();
  useEffect(() => {
    if (tongue) choose(tongue); // a shared link brings its language along, also to the pages opened from it
  }, [tongue]);
  const key = `${asks(q, tongue)}${coll ? `&coll=${encodeURIComponent(coll)}` : ""}${prophetic ? "&prophetic=true" : ""}`;
  const now = useApi<SearchResult>(q ? `/api/search?${key}` : null);
  const { error, retry } = now;
  // while a filter is applied to the same question, what was there stays until the new list is in
  const last = useRef<{ q: string; tongue: Tongue | null; data: SearchResult } | null>(null);
  if (now.data) last.current = { q, tongue, data: now.data };
  const data = now.data ?? (last.current?.q === q && last.current.tongue === tongue ? last.current.data : undefined);
  const loading = now.loading && !data;
  const colls = useApi<{ collections: Collection[] }>("/api/collections").data?.collections ?? [];
  const arabic = asked === null ? tongue === "ar" || (!tongue && data?.lang === "ar") : asked === "1"; // someone who asks in Arabic reads Arabic
  const change = (set: Record<string, string>) => {
    const p = new URLSearchParams(params);
    for (const [name, value] of Object.entries(set)) {
      if (value) p.set(name, value);
      else p.delete(name);
    }
    go(`/search?${p}`, { replace: true });
  };

  if (!q)
    return (
      <div className="page narrow">
        <h1>{t("What would you like to know?")}</h1>
        <p>{t("Type a question or a few words in the box above. You can also enter a reference, such as “muslim 2564”, or paste a narration to find where it comes from.")}</p>
      </div>
    );
  if (error) return <Trouble error={error} retry={retry} />;
  const name = colls.find((c) => c.id === coll)?.name_en;
  const respelt = Object.entries(data?.respelt ?? {});
  return (
    <div className="page">
      <h1 className={q.length > 160 ? "asked long" : "asked"} dir="auto">
        {q}
      </h1>
      {respelt.length > 0 && (
        <p className="soft">
          {tx("Read as {words}, which is how it is spelt in the translations.", {
            words: respelt.map(([typed, read], i) => (
              <span key={typed}>
                {i > 0 && ", "}
                {tx("{read} for “{typed}”", { read: <strong>{read}</strong>, typed })}
              </span>
            )),
          })}
        </p>
      )}
      {data?.translated && (
        <p className="note">
          {tx(
            "A program read your question in English as {question} and searched for that. If it says something else than you meant, ask it in other words. The hadith and fatwas are not translated by a program: they are shown in English, because our sources have none in Malay.",
            { question: <strong>“{data.translated}”</strong> },
          )}
        </p>
      )}
      {data?.only && (
        <p className="soft">
          {t("Only {book}, as you asked.", { book: ref(data.only.name) })}{" "}
          <Link href={`/search?q=${encodeURIComponent(data.only.about)}`}>{t("Search every collection for “{words}”", { words: data.only.about })}</Link>
        </p>
      )}
      {AT_RISK.test(q) && (
        <p className="note">
          {t("If you are thinking about ending your life, please talk to someone now: a person you trust, a doctor, or a helpline.")}{" "}
          {tx("{link} lists free ones in many countries.", { link: <a href="https://findahelpline.com">findahelpline.com</a> })}
        </p>
      )}
      {loading && <Waiting what={t("Reading through the narrations")} />}
      {data?.no_such && (
        <section className="answer none">
          <h2>
            {t("There is no hadith {n} in {book}", { n: data.no_such.num, book: ref(data.no_such.coll_name) })}
          </h2>
          <p>
            {tx("Its numbers run up to {n} here. Editions number differently, so try a few of the words instead, or {link}.", {
              n: num(data.no_such.last),
              link: <Link href={`/collections/${data.no_such.coll}`}>{t("look through the book")}</Link>,
            })}
          </p>
        </section>
      )}
      {data?.exact && (
        <section className="exact">
          <h2>{t("The hadith you named")}</h2>
          <Item card={data.exact} arabic={arabic} />
        </section>
      )}
      {data && !data.exact && !data.no_such && (
        <>
          {fatwas(data) > 0 && data.total > 0 && !AT_RISK.test(q) && (
            <nav className="onpage" aria-label={t("On this page")}>
              <a href="#narrations">{plural(data.total, "narration")}</a>
              <a href="#fatwas">{plural(fatwas(data), "fatwa")}</a>
            </nav>
          )}
          {data.closest_weak && <Doubtful card={data.closest_weak} arabic={arabic} />}
          <Answer data={data} />
          {fatwas(data) > 0 && !AT_RISK.test(q) && <Scholars key={`fatwas ${q}`} data={data} q={q} />}
          {data.books.length > 0 && !coll && <Books books={data.books} />}
          <div className="controls" id="narrations">
            <p className="count" role="status">
              {data.total ? (
                <>
                  {tx(data.confident ? "{n} found, the most authentic first" : "{n} that may be related, the most authentic first", { n: <strong>{plural(data.total, "narration")}</strong> })}
                </>
              ) : (
                t("No narrations to show")
              )}
            </p>
            <label>
              <span className="sr">{t("Collection")}</span>
              <select value={coll} onChange={(e) => change({ coll: e.target.value })}>
                <option value="">{t("All collections")}</option>
                {colls.map((c) => (
                  <option key={c.id} value={c.id}>
                    {ref(c.name_en)}
                  </option>
                ))}
              </select>
            </label>
            <label className="tick">
              <input type="checkbox" checked={prophetic} onChange={(e) => change({ prophetic: e.target.checked ? "1" : "" })} />{t("Only from the Prophet ﷺ")}</label>
            <label className="tick" hidden={tongue === "ar"}>
              <input
                type="checkbox"
                checked={arabic}
                onChange={(e) => {
                  const v = e.target.checked ? "1" : "0";
                  setAsked(v);
                }}
              />{t("Show Arabic")}</label>
          </div>
          {(name || prophetic) && (
            <p className="row filters">
              <span>
                {t("Showing only {what}.", { what: [name && ref(name), prophetic && t("what is attributed to the Prophet ﷺ")].filter(Boolean).join(", ") })}
              </span>
              <button className="link" onClick={() => change({ coll: "", prophetic: "" })}>{t("Show everything")}</button>
            </p>
          )}
          {data.tiers.length > 1 && (
            <nav className="jump" aria-label={t("Jump to a grading")}>
              {data.tiers.map((t) => (
                <a key={t.tier} href={`#${t.key}`}>
                  <Grade tier={t.tier}>{t.name}</Grade> {num(t.count)}
                </a>
              ))}
            </nav>
          )}
          <div className={now.loading ? "thread busy" : "thread"} aria-busy={now.loading}>
            {data.tiers.map((t) => (
              <Tier key={`${key}|${t.tier}`} block={t} query={key} arabic={arabic} />
            ))}
          </div>
          {!data.total && (
            <p className="empty">
              {coll || prophetic
                ? t("Nothing matches with these filters. Show everything, or try another collection.")
                : t("Try other words, or a simpler question. A single word such as “patience” often works well.")}
            </p>
          )}
          {data.library.count > 0 && <Library key={q} data={data} q={q} />}
        </>
      )}
    </div>
  );
}

const quoted = (words: string[]) => new Intl.ListFormat(tongueNow(), { type: "disjunction" }).format(words.map((w) => `“${w}”`));

/** The narration nearest to the question, where that is one the scholars do not accept, or not all of it. */
function Doubtful({ card, arabic }: { card: Card; arabic: boolean }) {
  return (
    <section className="answer doubt">
      <h2>
        {t(
          card.tier === 3 ? "The narration closest to your words is one that scholars differ on"
          : card.tier === 6 ? "The narration closest to your words has no grading in our sources"
          : card.tier === 4 ? "The narration closest to your words is graded weak"
          : "The narration closest to your words is graded very weak or fabricated",
        )}
      </h2>
      <Item card={card} arabic={arabic} />
    </section>
  );
}

function Answer({ data }: { data: SearchResult }) {
  const urdu = useTongue() === "ur";
  if (!data.answer.length) {
    if (data.closest_weak) return null;
    if (data.absent.length)
      return (
        <section className="answer none">
          <h2>{t(data.lang === "ar" ? "The narrations here never use {words}" : "The translations here never use {words}", { words: quoted(data.absent) })}</h2>
          <p>
            {fatwas(data) > 0
              ? t("Scholars have been asked about it, and their answers are below. The narrations after them are the closest we have. They were not said about this.")
              : data.total
              ? t("What follows is the closest we have. It was not said about this, so ask a scholar whether and how it applies.")
              : t("That is not a ruling either way: a scholar can tell you how the question is approached.")}
          </p>
        </section>
      );
    return (
      <section className="answer none">
        <h2>{t("No clear answer in these collections")}</h2>
        {TERM.test(data.query) && (
          <p>
            {tx("Words such as sahih, hasan and isnad are explained under {link}.", { link: <Link href="/how-it-works">{t("How it works")}</Link> })}
          </p>
        )}
        <p>
          {fatwas(data) > 0
            ? t("We did not find an authentic narration that answers this directly. Below is what scholars answered when they were asked, then narrations that may touch on the subject.")
            : data.total
            ? t("We did not find an authentic narration that answers this directly. What follows may touch on the subject, so read it with that in mind.")
            : t("We did not find a narration that answers this. That is not a ruling either way: a scholar can tell you how the question is approached.")}
        </p>
        {data.query.split(/\s+/).length > 11 && <p>{t("A long question is harder to match. Try the heart of it in a few words, such as “keeping in touch with my father’s friends”.")}</p>}
      </section>
    );
  }
  return (
    <section className="answer" aria-labelledby="answer-h">
      <h2 id="answer-h">{data.closest_weak ? t("What accepted narrations say about it") : t("In the words of the narrations")}</h2>
      <ul>
        {data.answer.map((a) => (
          <li key={a.slug}>
            {urdu && a.ur ? (
              <blockquote>
                <Fold lines={6}>
                  <Urdu>{a.ur.text}</Urdu>
                </Fold>
              </blockquote>
            ) : a.ar ? (
              <blockquote>
                <Fold lines={6}>
                  <Arabic>{a.ar}</Arabic>
                </Fold>
              </blockquote>
            ) : (
              <blockquote {...ENGLISH}>
                {a.before ? "… " : opening(a, a.text)}
                {a.text}
                {a.after && " …"}
              </blockquote>
            )}
            <p className="ref">
              <Link href={`/hadith/${a.slug}`}>{ref(a.label)}</Link>
              <Grade tier={a.tier}>{a.grade}</Grade>
              <span className="soft">
                {tx("from {who}", { who: <Teller card={a} /> })}
              </span>
              {a.type && KIND[a.type] && <span className="soft">{t(KIND[a.type])}</span>}
              {!a.ar && !(urdu && a.ur) && (a.before || a.after) && <span className="soft">{t("part of a longer narration")}</span>}
            </p>
          </li>
        ))}
      </ul>
      {data.absent.length > 0 && <p className="small">{t(data.lang === "ar" ? "The narrations here never use {words}" : "The translations here never use {words}", { words: quoted(data.absent) }) + stop()} {t("These speak to the rest of the question.")}</p>}
      <p className="small soft">{t("These are exact quotations. A program picked them because their wording comes close to the question, so it can pick badly. Open the narration before you rely on a part of it, and ask a qualified scholar for a ruling.")}</p>
      {data.llm && <Summary key={data.query} q={data.query} />}
    </section>
  );
}

const fatwas = (data: SearchResult) => data.fatwas.count + data.fatwas.other.count;

/** What scholars answered when someone asked much the same, in the language of the question first. */
function Scholars({ data, q }: { data: SearchResult; q: string }) {
  const { other, ...own } = data.fatwas;
  return (
    <section className="scholars" id="fatwas" aria-labelledby="fatwas-h">
      <h2 id="fatwas-h">{t("What scholars have answered")}</h2>
      <p className="soft">
        {own.bodies + other.bodies > 1 ? t("Opinions of different bodies, who do not always agree.") : t("An opinion, which other scholars may not share.")}{" "}
        <Link href="/fatwas">{t("Who they are")}</Link>
      </p>
      {own.count > 0 && <Answers q={q} part={own} />}
      {other.count > 0 && (
        <>
          <h3>{t(`In ${TONGUE[other.lang]}`)}</h3>
          <Answers q={q} part={other} />
        </>
      )}
    </section>
  );
}

/** One answer from each body first, and all of them on request. */
function Answers({ q, part: { lang, count, items } }: { q: string; part: Fatwas }) {
  const [all, setAll] = useKept(`all fatwas ${lang} ${q}`, false);
  return (
    <>
      {all ? (
        <Every q={q} lang={lang} count={count} />
      ) : (
        <div className="fatwas">
          {items.map((f) => (
            <FatwaItem key={f.body + f.num} card={f} />
          ))}
        </div>
      )}
      {!all && count > items.length && (
        <button className="btn quiet" onClick={() => setAll(true)}>
          {t(lang === "ur" ? "Show all {n} in Urdu" : "Show all {n} fatwas on this", { n: num(count) })}
        </button>
      )}
    </>
  );
}

function Every({ q, lang, count }: { q: string; lang: Fatwas["lang"]; count: number }) {
  const tongue = useTongue();
  const from = `/api/search/fatwas?${asks(q, tongue)}&lang=${lang}&limit=12&offset=`;
  const load = (n: number) => get<{ items: FatwaCard[] }>(from + n);
  const first = useApi<{ items: FatwaCard[] }>(`${from}0`);
  const { items, list, button } = useMore<FatwaCard>(`every fatwa ${lang} ${tongue} ${q}`, count, first.data?.items ?? [], load);
  if (first.error) return <Trouble error={first.error} retry={first.retry} inline />;
  if (!first.data) return <Waiting what={t("Collecting the fatwas")} />;
  return (
    <>
      <div className="fatwas" ref={list}>
        {items.map((f) => (
          <FatwaItem key={f.body + f.num} card={f} />
        ))}
      </div>
      {button(12)}
    </>
  );
}

/** The compilers sorted their collections by subject, so a topic often has whole books. */
function Books({ books }: { books: SearchResult["books"] }) {
  const by = new Map<string, SearchResult["books"]>();
  for (const b of books) by.set(b.coll_name, [...(by.get(b.coll_name) ?? []), b]);
  return (
    <details className="books">
      <summary>
        {t("Read a whole book on this topic")} <span className="soft">({t("{b} in {c}", { b: plural(books.length, "book"), c: plural(by.size, "collection") })})</span>
      </summary>
      <dl>
        {[...by].map(([name, list]) => (
          <div key={name}>
            <dt>{ref(name)}</dt>
            <dd>
              {list.map((b) => (
                <span key={b.book}>
                  <Link href={`/collections/${b.coll}/${b.book}`}>{rtl() ? b.ar || b.en : b.en || b.ar}</Link> <span className="soft">{num(b.n)}</span>
                </span>
              ))}
            </dd>
          </div>
        ))}
      </dl>
    </details>
  );
}

function Summary({ q }: { q: string }) {
  const tongue = useTongue();
  const [state, setState] = useState<SummaryResult | "busy" | null>(null);
  if (state === "busy") return <Waiting what={t("Claude is reading the narrations found")} />;
  if (!state)
    return (
      <button
        className="btn quiet"
        onClick={() => {
          setState("busy");
          get<SummaryResult>(`/api/summary?${asks(q, tongue)}`, { method: "POST" }).then(setState, (e: Error) => setState({ ok: false, error: e.message }));
        }}
      >{t("Summarise with Claude")}</button>
    );
  if (!state.ok)
    return (
      <div className="row" role="alert">
        <p>{t(state.error ?? "")}</p>
        <button className="btn quiet" onClick={() => setState(null)}>{t("Close")}</button>
      </div>
    );
  if (!state.answered) return <p role="status">{t("Claude read the narrations found and did not see one that answers this.")}</p>;
  return (
    <div className="summary" role="status">
      <h3>{t("Summary by Claude")}</h3>
      <ul>
        {state.points!.map((p, i) => (
          <li key={i}>
            <p>{p.statement}</p>
            <blockquote>{p.quote}</blockquote>
            <p className="ref">
              <Link href={`/hadith/${p.slug}`}>{ref(p.label)}</Link>
              <Grade tier={p.tier}>{p.grade}</Grade>
            </p>
          </li>
        ))}
      </ul>
      <p className="small soft">{t("Written by an AI from the narrations above. Every quotation was checked against its source word for word. The sentences around them were not.")}</p>
    </div>
  );
}

function Tier({ block, query, arabic }: { block: TierBlock; query: string; arabic: boolean }) {
  const { items, list, button } = useMore<Card>(`more ${query}|${block.tier}`, block.count, block.items, (n) => get(`/api/search?${query}&tier=${block.tier}&offset=${n}&limit=20`));
  return (
    <section className={`tier t${block.tier}`} id={block.key} aria-labelledby={`${block.key}-h`}>
      <h2 id={`${block.key}-h`}>{t(block.name)}</h2>
      <p className="gloss">
        {said(block.gloss) + stop()} {plural(block.count, "narration") + stop()} <Link href="/how-it-works">{t("More about the gradings")}</Link>
      </p>
      <div className="plain-list" ref={list}>
        {items.map((c) => (
          <Item key={c.slug} card={c} arabic={arabic} />
        ))}
      </div>
      {button(20)}
    </section>
  );
}

function Library({ data, q }: { data: SearchResult; q: string }) {
  const tongue = useTongue();
  const [open, setOpen] = useKept(`library ${q}`, false);
  const { items, list, button } = useMore<LibraryCard>(`more library ${tongue} ${q}`, data.library.count, data.library.items, (n) => get(`/api/search/library?${asks(q, tongue)}&offset=${n}`));
  const n = data.library.count;
  return (
    <details className="library" open={open} onToggle={(e) => setOpen(e.currentTarget.open)}>
      <summary>
        <h2>{t("More from the Arabic library")}</h2>
        <span className="soft">{data.library.more ? t("The {n} closest narrations that are not in the collections above", { n }) : t("{n} not in the collections above", { n: plural(n, "narration") })}</span>
      </summary>
      <p className="soft">{t("These come from hundreds of other books. They have not been translated, and most have no grading in our sources.")}</p>
      <div className="plain-list" ref={list}>
        {items.map((c) => (
          <LibraryItem key={c.id} card={c} />
        ))}
      </div>
      {button(12)}
    </details>
  );
}


