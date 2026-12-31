import { useState } from "react";
import { Link } from "wouter";
import { get, useApi, useKept, type FatwaCard, type Fatwas, type Hadith as H, type Place, type Routes, type Verdict } from "../api";
import { ENGLISH, ref, rtl, said as say, stop, t, tongueNow, tx } from "../lang";
import { Arabic, En, Grade, Linked, Teller, Trouble, Waiting, gradedBy, num, personName, plural, year } from "../parts/bits";
import { FatwaItem, TONGUE } from "../parts/Fatwa";
import { Fold } from "../parts/Item";
import { useMore } from "../parts/more";
import { Urdu, useTongue } from "../parts/tongue";
import { Tree } from "../parts/Tree";

export function Hadith({ slug }: { slug: string }) {
  const { data: h, error, retry } = useApi<H>(`/api/hadith/${encodeURIComponent(slug)}`);
  const tongue = useTongue();
  if (error) return <Trouble error={error} retry={retry} />;
  if (!h) return <Waiting what={t("Opening the narration")} />;
  const urdu = tongue === "ur";
  const long = h.en.length > 2600 || h.ar.length > 2600;
  const fold = (x: React.ReactNode, lines: number) => (long ? <Fold lines={lines}>{x}</Fold> : x);
  return (
    <article className="page hadith">
      <nav className="trail" aria-label={t("Where this is")}>
        <Link href={`/collections/${h.coll}`}>{ref(h.coll_name)}</Link>
        <Link href={`/collections/${h.coll}/${h.book_no}`}>{(rtl() && h.book_ar) || h.book || t("Book {n}", { n: h.book_no })}</Link>
      </nav>
      <header className="title">
        <h1>{ref(h.label)}</h1>
        <Grade tier={h.verdict.tier}>{h.verdict.name}</Grade>
      </header>
      {h.chapter && <p className="chapter" dir="auto">{(rtl() && h.chapter_ar) || h.chapter}</p>}
      {h.notes.map((n) => (
        <p key={n} className="note" role="note">
          {say(n)}
          {h.points_to && n.startsWith("This entry only") && (
            <>
              {" "}
              {tx("It belongs to {link}.", { link: <Link href={`/hadith/${h.points_to.slug}`}>{ref(h.points_to.label)}</Link> })}
            </>
          )}
        </p>
      ))}
      <nav className="jump" aria-label={t("On this page")}>
        <a href="#grading">{t("How it is graded")}</a>
        <a href="#chain">{t("Who passed it on")}</a>
        {found(h) && <a href="#elsewhere">{t("Where else it is found")}</a>}
        {h.explanations.length > 0 && <a href="#meaning">{t("What it means")}</a>}
        {h.fatwas.count + h.fatwas.other.count > 0 && <a href="#fatwas">{t("Fatwas that cite it")}</a>}
      </nav>

      <div className="texts">
        <div className="reading">
          {urdu && h.ur ? (
            <>
              {h.ur.text.length > 2600 ? (
                <Fold lines={24}>
                  <Urdu>{h.ur.text}</Urdu>
                </Fold>
              ) : (
                <Urdu>{h.ur.text}</Urdu>
              )}
              <p className="small soft">
                {h.ur.of && `${t("This is the translation of {of}, which this entry quotes.", { of: ref(h.ur.of) })} `}
                {t("The Urdu was translated by a person, not by a program. Our source does not say by whom.")}
              </p>
            </>
          ) : h.en ? (
            <>
              {fold(
                <En>
                  {h.narrator && <span className="lead">{h.narrator} </span>}
                  {h.en}
                </En>,
                24,
              )}
              {h.note_en && (
                <p className="small soft footnote">
                  <strong>{t("Translator's note.")}</strong> <bdi {...ENGLISH}>{h.note_en.replace(/^(?:Translator's )?note\s?:\s*/i, "")}</bdi>
                </p>
              )}
            </>
          ) : h.elsewhere ? (
            <>
              <p className="soft">
                {tx("Our sources have no translation of this entry. The same Companion's narration is translated in {link}. The wording may differ a little:", {
                  link: <Link href={`/hadith/${h.elsewhere.slug}`}>{ref(h.elsewhere.label)}</Link>,
                })}
              </p>
              <En>
                {h.elsewhere.narrator && <span className="lead">{h.elsewhere.narrator} </span>}
                {h.elsewhere.en}
              </En>
            </>
          ) : (
            <p className="soft">{t("There is no English translation of this narration in our sources.")}</p>
          )}
          {!h.ur && urdu && h.en && <p className="small soft">{t("There is no Urdu translation of this one in our sources, so it is shown in English.")}</p>}
        </div>
        <div className="reading arabic">
          {fold(
            <Arabic>
              {h.isnad.length > 0 && (
                <span className="isnad">
                  <Linked segs={h.isnad} />
                </span>
              )}
              <Linked segs={h.matn} />
            </Arabic>,
            22,
          )}
        </div>
      </div>

      <dl className="facts">
        <div>
          <dt>{t("From")}</dt>
          <dd>
            {h.from.length || h.from_text ? <Teller card={h} /> : h.tree ? t("The chain does not name who told it") : t("No chain is recorded for this entry in our sources")}
          </dd>
        </div>
        {h.type_name && (
          <div>
            <dt>{t("Kind")}</dt>
            <dd>
              {t(h.type_name[0]) + stop()} <span className="soft">{t(h.type_name[1]) + stop()}</span>
            </dd>
          </div>
        )}
        <div>
          <dt>{t("Compiled by")}</dt>
          <dd>
            {t(h.author)}
            {h.died ? t(", died {year}", { year: year(h.died) }) : ""}
          </dd>
        </div>
        {h.source && (
          <div>
            <dt>{t("Quoted from")}</dt>
            <dd>
              <Link href={`/hadith/${h.source.slug}`}>{ref(h.source.label)}</Link>
            </dd>
          </div>
        )}
        {h.url && (
          <div>
            <dt>{t("Check it")}</dt>
            <dd>
              <a href={h.url} target="_blank" rel="noreferrer">{t("Read it on sunnah.com")}</a>
            </dd>
          </div>
        )}
      </dl>

      <Copy h={h} />

      <Grading v={h.verdict} h={h} />
      <Chain h={h} />
      <Elsewhere h={h} />
      {h.explanations.map((e) => (
        <section key={e.id} className="block" id="meaning">
          <h2>{t("What it means")}</h2>
          {e.lang === "en" ? (
            e.text.split(/\n+/).map((p, i) => (
              <p key={i} {...ENGLISH}>
                {p}
              </p>
            ))
          ) : (
            <>
              <p className="soft">{t("This explanation is available in Arabic only.")}</p>
              {e.text.split(/\n+/).map((p, i) => (
                <Arabic key={i} className="plain">
                  {p}
                </Arabic>
              ))}
            </>
          )}
          <p className="small soft">
            {tx("From {link}, reproduced unchanged. It was written for this wording: “{title}”", {
              link: (
                <a href={e.url} target="_blank" rel="noreferrer">
                  {t("HadeethEnc.com, no. {n}", { n: e.id })}
                </a>
              ),
              title: <bdi>{e.title}</bdi>,
            })}
          </p>
        </section>
      ))}

      {h.fatwas.count + h.fatwas.other.count > 0 && <CitedBy h={h} />}

      <nav className="pager" aria-label={t("Neighbouring entries")}>
        {h.prev ? <Link href={`/hadith/${h.prev.slug}`}>{t("Previous: {label}", { label: ref(h.prev.label) })}</Link> : <span />}
        <a href="#main">{t("Back to the top")}</a>
        {h.next ? <Link href={`/hadith/${h.next.slug}`}>{t("Next: {label}", { label: ref(h.next.label) })}</Link> : <span />}
      </nav>
    </article>
  );
}

/** Answers in which scholars rest on this narration. */
function CitedBy({ h }: { h: H }) {
  const { other, ...own } = h.fatwas;
  return (
    <section className="block" id="fatwas">
      <h2>{plural(own.count + other.count, "fatwa cites it", "fatwas cite it")}</h2>
      <p className="soft">{t("Answers of scholars that quote this narration. They are opinions: what is graded here is the narration, not the fatwa.")}</p>
      {own.count > 0 && <Citing slug={h.slug} part={own} />}
      {other.count > 0 && (
        <>
          <h3>
            {t(`{n} in ${TONGUE[other.lang]}`, { n: num(other.count) })}
          </h3>
          <Citing slug={h.slug} part={other} />
        </>
      )}
    </section>
  );
}

function Citing({ slug, part }: { slug: string; part: Fatwas }) {
  const { items, list, button } = useMore<FatwaCard>(`fatwas ${part.lang} ${slug}`, part.count, part.items, (n) => get(`/api/hadith/${encodeURIComponent(slug)}/fatwas?lang=${part.lang}&offset=${n}&limit=12`));
  return (
    <>
      <div className="fatwas" ref={list}>
        {items.map((f) => (
          <FatwaItem key={f.body + f.num} card={f} note={f.own ? undefined : t("Cites the same hadith from another collection")} />
        ))}
      </div>
      {button(12)}
    </>
  );
}

/** The text never leaves without its reference and its grading. */
function Copy({ h }: { h: H }) {
  const [said, setSaid] = useState("");
  const text = [
    rtl() && (h.ur || tongueNow() === "ar") ? (tongueNow() === "ur" ? h.ur!.text : h.ar) : h.en ? [h.narrator, h.en].filter(Boolean).join(" ") : h.ar,
    [`${ref(h.label)}. ${t(h.verdict.name)}`, gradedBy(h)].filter(Boolean).join(" "),
    h.from.length ? t("From {who}", { who: h.from.map(personName).join(", ") }) : h.from_text ? t("From {who}", { who: h.from_text }) : "",
    ...h.notes.map((n) => t("Note: {n}", { n: say(n) })),
    h.url ?? "",
  ]
    .filter(Boolean)
    .join("\n\n");
  const copy = async () => {
    try {
      if (navigator.clipboard) await navigator.clipboard.writeText(text);
      else {
        // a page opened over plain http from another device has no clipboard access
        const box = document.body.appendChild(Object.assign(document.createElement("textarea"), { value: text }));
        box.select();
        const ok = document.execCommand("copy");
        box.remove();
        if (!ok) throw new Error();
      }
      setSaid(t("Copied"));
    } catch {
      setSaid(t("This browser does not allow copying. Select the text instead."));
    }
    setTimeout(() => setSaid(""), 4000);
  };
  return (
    <p className="row">
      <button className="btn quiet" onClick={copy}>{t("Copy with reference and grading")}</button>
      <span role="status" className="soft">
        {said}
      </span>
    </p>
  );
}

// Words a reader meets in the rulings.
const TERMS: [RegExp, string, string][] = [
  [/isna+d|\bchain\b/i, "Isnad", "the chain of narrators. A ruling on the chain alone does not settle the wording."],
  [/ghai?r|لغيره/i, "Li ghayrihi", "raised to this grade by other reports that support it."],
  [/shadh|شاذ/i, "Shadh", "a trustworthy narrator reports it against others who are more reliable."],
  [/munkar|منكر/i, "Munkar", "a weak narrator reports it against reliable ones."],
  [/mursal|مرسل/i, "Mursal", "the chain does not say who heard it from the Prophet."],
  [/gharib|غريب/i, "Gharib", "at some point in the chain only one person tells it."],
  [/mawquf|mauquf|موقوف/i, "Mawquf", "the words of a Companion, not of the Prophet."],
  [/maudu|mawdu|موضوع/i, "Mawdu'", "fabricated."],
];

export function Grading({ v, h }: { v: Verdict; h: Pick<H, "grades"> }) {
  const said = h.grades.map((g) => `${g.label} ${g.ar ?? ""}`).join(" ");
  const terms = TERMS.filter(([rx]) => rx.test(said));
  return (
    <section className="block" id="grading">
      <h2>{t("How it is graded")}</h2>
      <p>
        <Grade tier={v.tier}>{v.name}</Grade> <span className="soft">{t(v.gloss) + stop()}</span> {say(v.why)}
      </p>
      {h.grades.length > 0 && (
        <table className="grades">
          <thead>
            <tr>
              <th scope="col">{t("Scholar")}</th>
              <th scope="col">{t("Their words")}</th>
              <th scope="col" className="wide">{t("Where from")}</th>
            </tr>
          </thead>
          <tbody>
            {h.grades.map((g, i) => (
              <tr key={i}>
                <th scope="row">{t(g.by)}</th>
                <td>
                  {g.label && !(rtl() && g.ar) && <bdi>{g.label}</bdi>}
                  {g.ar && (
                    <bdi lang="ar" className="ar-inline">
                      {g.ar}
                    </bdi>
                  )}
                </td>
                <td className="wide soft">{g.edition ? <bdi>{g.edition}</bdi> : g.kind === "compiler" ? t("The text of the book itself") : t("Published gradings")}</td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
      {terms.length > 0 && (
        <dl className="terms small">
          {terms.map(([, name, d]) => (
            <div key={name}>
              <dt>{t(name)}</dt>
              <dd>{t(d)}</dd>
            </div>
          ))}
        </dl>
      )}
    </section>
  );
}

const SCOPE = { six: "the six books", nine: "the nine books", all: "the whole library" } as const;

function Chain({ h }: { h: H }) {
  const [every, setEvery] = useKept(`every ${h.slug}`, false);
  const [scope, setScope] = useKept<keyof typeof SCOPE>(`scope ${h.slug}`, "six");
  const [person, setPerson] = useKept(`person ${h.slug}`, "");
  const url = every && h.record !== null ? `/api/routes/${h.record}?scope=${scope}${person ? `&companion=${person}` : ""}` : null;
  const { data: r, error, loading, retry } = useApi<Routes>(url);
  const pivot = r?.pivot != null ? r.nodes.find((n) => n.id === r.pivot) : undefined;
  if (!h.tree && h.record === null)
    return (
      <section className="block" id="chain">
        <h2>{t("Who passed it on")}</h2>
        <p>{t("Our sources do not record a chain of narrators for this entry.")}</p>
      </section>
    );
  return (
    <section className="block chain" id="chain">
      <h2>{t("Who passed it on")}</h2>
      {h.record !== null && (
        <div className="switch" role="group" aria-label={t("Which chains to draw")}>
          <button aria-pressed={!every} onClick={() => setEvery(false)}>{t("This narration")}</button>
          <button aria-pressed={every} onClick={() => setEvery(true)}>{t("Every route it took")}</button>
        </div>
      )}
      {!every &&
        (h.tree ? (
          <>
            <p className="soft">
              {[
                h.tree_how === "recorded"
                  ? t("Read it from the top: each person passed it to the one below, down to the author of the book.")
                  : t("Read it from the top: each person passed it to the one below, down to the man who told the author."),
                h.tree.chains > 1 && t("It came to him by {n} routes.", { n: num(h.tree.chains) }),
                h.source && t("This is the chain of {source}, which the anthology quotes.", { source: ref(h.source.label) }),
                h.tree_how !== "recorded" && t("The library has no recorded chain here, so this one was read from the names in the Arabic text."),
                h.tree_shared && t("The library keeps several entries together at this point, so some of these routes may belong to the neighbouring entry."),
              ]
                .filter(Boolean)
                .join(" ")}
            </p>
            <Tree data={h.tree} label={t("Chain of narrators of {label}", { label: ref(h.label) })} />
          </>
        ) : (
          <p>{t("Our sources do not record a chain for this entry. You can still see the routes of the same narration elsewhere.")}</p>
        ))}
      {every && (
        <>
          <div className="controls">
            <label>
              {t("Look in")}{" "}
              <select
                value={scope}
                onChange={(e) => {
                  setPerson("");
                  setScope(e.target.value as keyof typeof SCOPE);
                }}
              >
                {Object.entries(SCOPE).map(([k, name]) => (
                  <option key={k} value={k}>
                    {t(name)}
                  </option>
                ))}
              </select>
            </label>
            {r && (r.companions.length > 1 || person) && (
              <label>
                {t("from")}{" "}
                <select value={person} onChange={(e) => setPerson(e.target.value)}>
                  <option value="">{t("everyone who told it")}</option>
                  {r.companions.map((c) => (
                    <option key={c.id} value={c.id}>
                      {personName(c)} ({num(c.routes)})
                    </option>
                  ))}
                </select>
              </label>
            )}
          </div>
          {loading && <Waiting what={t("Drawing the routes")} />}
          {error && <Trouble error={error} retry={retry} inline />}
          {r && r.total === 0 && <p>{t("No chains are recorded there. Try the whole library.")}</p>}
          {r && r.total > 0 && (
            <>
              <p className="soft">
                {[
                  person
                    ? t("{n} in {scope} of the {all} there are.", { n: plural(r.total, "route"), scope: t(SCOPE[scope]), all: num(r.all) })
                    : t("{n} in {scope}.", { n: plural(r.total, "route"), scope: t(SCOPE[scope]) }),
                  r.shown < r.total && t("The first {n} are drawn. Choose one Companion to see theirs apart.", { n: num(r.shown) }),
                  pivot && t("The routes branch out most from {who}.", { who: personName(pivot) }),
                ]
                  .filter(Boolean)
                  .join(" ")}
              </p>
              <Tree data={r} pivot={r.pivot} label={t("Every recorded route of {label} in {scope}", { label: ref(h.label), scope: t(SCOPE[scope]) })} />
            </>
          )}
        </>
      )}
    </section>
  );
}

function Places({ items }: { items: Place[] }) {
  const [all, setAll] = useState(false);
  const shown = all ? items : items.slice(0, 12);
  return (
    <>
      <ul className="places">
        {shown.map((p) => (
          <li key={p.slug}>
            <Link href={`/hadith/${p.slug}`}>{ref(p.label)}</Link>
            <Grade tier={p.tier}>{p.grade}</Grade>
          </li>
        ))}
      </ul>
      {items.length > shown.length && (
        <button className="btn quiet" onClick={() => setAll(true)}>
          {t("Show all {n}", { n: num(items.length) })}
        </button>
      )}
    </>
  );
}

const found = (h: H) => h.parallels.collections.length + h.parallels.related.length + h.quoted_in.length > 0 || h.parallels.library > 1;

function Elsewhere({ h }: { h: H }) {
  const { collections: c, related, library, books } = h.parallels;
  if (!found(h)) return null;
  return (
    <section className="block" id="elsewhere">
      <h2>{t("The same narration elsewhere")}</h2>
      {c.length > 0 ? (
        <>
          <p className="soft">{t("Entries that report the same thing in much the same words. Each has its own chain and its own grading.")}</p>
          <Places items={c} />
        </>
      ) : (
        <p className="soft">{t("We did not find it in the other collections.")}</p>
      )}
      {h.quoted_in.length > 0 && (
        <p>
          {t("Quoted in")}{" "}
          {h.quoted_in.map((q, i) => (
            <span key={q.slug}>
              {i > 0 && ", "}
              <Link href={`/hadith/${q.slug}`}>{ref(q.label)}</Link>
            </span>
          ))}
          .
        </p>
      )}
      {library > 1 && (
        <details>
          <summary>
            {t("{n} of it in {b} of the Arabic library", { n: plural(library, "report"), b: plural(books.length, "book") })}
          </summary>
          <ul className="places books">
            {books.map((b) => (
              <li key={b.id}>
                <Link href={`/library/${b.first}`}>
                  <bdi lang="ar">{b.name}</bdi>
                </Link>
                <span className="soft">
                  <bdi lang="ar">{b.author}</bdi>
                  {b.died ? t(", died {year}", { year: t("{ah} AH", { ah: b.died }) }) : ""}
                  {b.n > 1 && t(", {n} times", { n: b.n })}
                </span>
              </li>
            ))}
          </ul>
        </details>
      )}
      {related.length > 0 && (
        <details>
          <summary>{t("{n} on the same subject", { n: plural(related.length, "other entry", "other entries") })}</summary>
          <p className="soft">{t("Not the same narration: another part of the event, or something close to it told by someone else.")}</p>
          <Places items={related} />
        </details>
      )}
    </section>
  );
}
