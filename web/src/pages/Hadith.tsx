import { useState } from "react";
import { Link } from "wouter";
import { get, useApi, useKept, type FatwaCard, type Fatwas, type Hadith as H, type Place, type Routes, type Verdict } from "../api";
import { Arabic, Grade, Linked, Teller, Trouble, Waiting, gradedBy, num, personName, plural, year } from "../parts/bits";
import { FatwaItem, TONGUE } from "../parts/Fatwa";
import { Fold } from "../parts/Item";
import { useMore } from "../parts/more";
import { Urdu, useTongue } from "../parts/tongue";
import { Tree } from "../parts/Tree";

export function Hadith({ slug }: { slug: string }) {
  const { data: h, error, retry } = useApi<H>(`/api/hadith/${encodeURIComponent(slug)}`);
  const tongue = useTongue();
  if (error) return <Trouble error={error} retry={retry} />;
  if (!h) return <Waiting what="Opening the narration" />;
  const urdu = tongue === "ur";
  const long = h.en.length > 2600 || h.ar.length > 2600;
  const fold = (x: React.ReactNode, lines: number) => (long ? <Fold lines={lines}>{x}</Fold> : x);
  return (
    <article className="page hadith">
      <nav className="trail" aria-label="Where this is">
        <Link href={`/collections/${h.coll}`}>{h.coll_name}</Link>
        <Link href={`/collections/${h.coll}/${h.book_no}`}>{h.book || `Book ${h.book_no}`}</Link>
      </nav>
      <header className="title">
        <h1>{h.label}</h1>
        <Grade tier={h.verdict.tier}>{h.verdict.name}</Grade>
      </header>
      {h.chapter && <p className="chapter">{h.chapter}</p>}
      {h.notes.map((n) => (
        <p key={n} className="note" role="note">
          {n}
          {h.points_to && n.startsWith("This entry only") && (
            <>
              {" "}
              It belongs to <Link href={`/hadith/${h.points_to.slug}`}>{h.points_to.label}</Link>.
            </>
          )}
        </p>
      ))}
      <nav className="jump" aria-label="On this page">
        <a href="#grading">How it is graded</a>
        <a href="#chain">Who passed it on</a>
        {found(h) && <a href="#elsewhere">Where else it is found</a>}
        {h.explanations.length > 0 && <a href="#meaning">What it means</a>}
        {h.fatwas.count + h.fatwas.other.count > 0 && <a href="#fatwas">Fatwas that cite it</a>}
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
                {h.ur.of && `This is the translation of ${h.ur.of}, which this entry quotes. `}The Urdu was translated by a person, not by a program. Our source does not say by whom.
              </p>
            </>
          ) : h.en ? (
            <>
              {fold(
                <p className="en">
                  {h.narrator && <span className="lead">{h.narrator} </span>}
                  {h.en}
                </p>,
                24,
              )}
              {h.note_en && (
                <p className="small soft footnote">
                  <strong>Translator's note.</strong> {h.note_en.replace(/^(?:Translator's )?note\s?:\s*/i, "")}
                </p>
              )}
            </>
          ) : h.elsewhere ? (
            <>
              <p className="soft">
                Our sources have no translation of this entry. The same Companion's narration is translated in{" "}
                <Link href={`/hadith/${h.elsewhere.slug}`}>{h.elsewhere.label}</Link>. The wording may differ a little:
              </p>
              <p className="en">
                {h.elsewhere.narrator && <span className="lead">{h.elsewhere.narrator} </span>}
                {h.elsewhere.en}
              </p>
            </>
          ) : (
            <p className="soft">There is no English translation of this narration in our sources.</p>
          )}
          {!h.ur && urdu && h.en && <p className="small soft">There is no Urdu translation of this one in our sources, so it is shown in English.</p>}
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
          <dt>From</dt>
          <dd>
            {h.from.length || h.from_text ? <Teller card={h} /> : h.tree ? "The chain does not name who told it" : "No chain is recorded for this entry in our sources"}
          </dd>
        </div>
        {h.type_name && (
          <div>
            <dt>Kind</dt>
            <dd>
              {h.type_name[0]}. <span className="soft">{h.type_name[1]}.</span>
            </dd>
          </div>
        )}
        <div>
          <dt>Compiled by</dt>
          <dd>
            {h.author}
            {h.died ? `, died ${year(h.died)}` : ""}
          </dd>
        </div>
        {h.source && (
          <div>
            <dt>Quoted from</dt>
            <dd>
              <Link href={`/hadith/${h.source.slug}`}>{h.source.label}</Link>
            </dd>
          </div>
        )}
        {h.url && (
          <div>
            <dt>Check it</dt>
            <dd>
              <a href={h.url} target="_blank" rel="noreferrer">
                Read it on sunnah.com
              </a>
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
          <h2>What it means</h2>
          {e.lang === "en" ? (
            e.text.split(/\n+/).map((p, i) => <p key={i}>{p}</p>)
          ) : (
            <>
              <p className="soft">This explanation is available in Arabic only.</p>
              {e.text.split(/\n+/).map((p, i) => (
                <Arabic key={i} className="plain">
                  {p}
                </Arabic>
              ))}
            </>
          )}
          <p className="small soft">
            From{" "}
            <a href={e.url} target="_blank" rel="noreferrer">
              HadeethEnc.com, no. {e.id}
            </a>
            , reproduced unchanged. It was written for this wording: “{e.title}”
          </p>
        </section>
      ))}

      {h.fatwas.count + h.fatwas.other.count > 0 && <CitedBy h={h} />}

      <nav className="pager" aria-label="Neighbouring entries">
        {h.prev ? <Link href={`/hadith/${h.prev.slug}`}>Previous: {h.prev.label}</Link> : <span />}
        <a href="#main">Back to the top</a>
        {h.next ? <Link href={`/hadith/${h.next.slug}`}>Next: {h.next.label}</Link> : <span />}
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
      <p className="soft">Answers of scholars that quote this narration. They are opinions: what is graded here is the narration, not the fatwa.</p>
      {own.count > 0 && <Citing slug={h.slug} part={own} />}
      {other.count > 0 && (
        <>
          <h3>
            {num(other.count)} in {TONGUE[other.lang]}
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
          <FatwaItem key={f.body + f.num} card={f} note={f.own ? undefined : "Cites the same hadith from another collection"} />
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
    h.en ? [h.narrator, h.en].filter(Boolean).join(" ") : h.ar,
    [`${h.label}. ${h.verdict.name}`, gradedBy(h)].filter(Boolean).join(" "),
    h.from.length ? `From ${h.from.map(personName).join(", ")}` : h.from_text ? `From ${h.from_text}` : "",
    ...h.notes.map((n) => `Note: ${n}`),
    h.url ?? "",
  ]
    .filter(Boolean)
    .join("\n\n");
  const copy = async () => {
    try {
      if (navigator.clipboard) await navigator.clipboard.writeText(text);
      else {
        // a page opened over plain http from another device has no clipboard access
        const t = document.body.appendChild(Object.assign(document.createElement("textarea"), { value: text }));
        t.select();
        const ok = document.execCommand("copy");
        t.remove();
        if (!ok) throw new Error();
      }
      setSaid("Copied");
    } catch {
      setSaid("This browser does not allow copying. Select the text instead.");
    }
    setTimeout(() => setSaid(""), 4000);
  };
  return (
    <p className="row">
      <button className="btn quiet" onClick={copy}>
        Copy with reference and grading
      </button>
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
      <h2>How it is graded</h2>
      <p>
        <Grade tier={v.tier}>{v.name}</Grade> <span className="soft">{v.gloss}.</span> {v.why}
      </p>
      {h.grades.length > 0 && (
        <table className="grades">
          <thead>
            <tr>
              <th scope="col">Scholar</th>
              <th scope="col">Their words</th>
              <th scope="col" className="wide">
                Where from
              </th>
            </tr>
          </thead>
          <tbody>
            {h.grades.map((g, i) => (
              <tr key={i}>
                <th scope="row">{g.by}</th>
                <td>
                  {g.label && <span>{g.label}</span>}
                  {g.ar && (
                    <bdi lang="ar" className="ar-inline">
                      {g.ar}
                    </bdi>
                  )}
                </td>
                <td className="wide soft">{g.edition ?? (g.kind === "compiler" ? "The text of the book itself" : "Published gradings")}</td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
      {terms.length > 0 && (
        <dl className="terms small">
          {terms.map(([, t, d]) => (
            <div key={t}>
              <dt>{t}</dt>
              <dd>{d}</dd>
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
        <h2>Who passed it on</h2>
        <p>Our sources do not record a chain of narrators for this entry.</p>
      </section>
    );
  return (
    <section className="block chain" id="chain">
      <h2>Who passed it on</h2>
      {h.record !== null && (
        <div className="switch" role="group" aria-label="Which chains to draw">
          <button aria-pressed={!every} onClick={() => setEvery(false)}>
            This narration
          </button>
          <button aria-pressed={every} onClick={() => setEvery(true)}>
            Every route it took
          </button>
        </div>
      )}
      {!every &&
        (h.tree ? (
          <>
            <p className="soft">
              Read it from the top: each person passed it to the one below, down to {h.tree_how === "recorded" ? "the author of the book" : "the man who told the author"}.
              {h.tree.chains > 1 && ` It came to him by ${num(h.tree.chains)} routes.`}
              {h.source && ` This is the chain of ${h.source.label}, which the anthology quotes.`}
              {h.tree_how !== "recorded" && " The library has no recorded chain here, so this one was read from the names in the Arabic text."}
              {h.tree_shared && " The library keeps several entries together at this point, so some of these routes may belong to the neighbouring entry."}
            </p>
            <Tree data={h.tree} label={`Chain of narrators of ${h.label}`} />
          </>
        ) : (
          <p>Our sources do not record a chain for this entry. You can still see the routes of the same narration elsewhere.</p>
        ))}
      {every && (
        <>
          <div className="controls">
            <label>
              Look in{" "}
              <select
                value={scope}
                onChange={(e) => {
                  setPerson("");
                  setScope(e.target.value as keyof typeof SCOPE);
                }}
              >
                {Object.entries(SCOPE).map(([k, t]) => (
                  <option key={k} value={k}>
                    {t}
                  </option>
                ))}
              </select>
            </label>
            {r && (r.companions.length > 1 || person) && (
              <label>
                from{" "}
                <select value={person} onChange={(e) => setPerson(e.target.value)}>
                  <option value="">everyone who told it</option>
                  {r.companions.map((c) => (
                    <option key={c.id} value={c.id}>
                      {personName(c)} ({num(c.routes)})
                    </option>
                  ))}
                </select>
              </label>
            )}
          </div>
          {loading && <Waiting what="Drawing the routes" />}
          {error && <Trouble error={error} retry={retry} inline />}
          {r && r.total === 0 && <p>No chains are recorded there. Try the whole library.</p>}
          {r && r.total > 0 && (
            <>
              <p className="soft">
                {plural(r.total, "route")} in {SCOPE[scope]}
                {person && ` of the ${num(r.all)} there are`}
                {r.shown < r.total && `, of which the first ${num(r.shown)} are drawn. Choose one Companion to see theirs apart`}.
                {pivot && ` The routes branch out most from ${personName(pivot)}.`}
              </p>
              <Tree data={r} pivot={r.pivot} label={`Every recorded route of ${h.label} in ${SCOPE[scope]}`} />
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
            <Link href={`/hadith/${p.slug}`}>{p.label}</Link>
            <Grade tier={p.tier}>{p.grade}</Grade>
          </li>
        ))}
      </ul>
      {items.length > shown.length && (
        <button className="btn quiet" onClick={() => setAll(true)}>
          Show all {num(items.length)}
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
      <h2>The same narration elsewhere</h2>
      {c.length > 0 ? (
        <>
          <p className="soft">Entries that report the same thing in much the same words. Each has its own chain and its own grading.</p>
          <Places items={c} />
        </>
      ) : (
        <p className="soft">We did not find it in the other collections.</p>
      )}
      {h.quoted_in.length > 0 && (
        <p>
          Quoted in{" "}
          {h.quoted_in.map((q, i) => (
            <span key={q.slug}>
              {i > 0 && ", "}
              <Link href={`/hadith/${q.slug}`}>{q.label}</Link>
            </span>
          ))}
          .
        </p>
      )}
      {library > 1 && (
        <details>
          <summary>
            {plural(library, "report")} of it in {plural(books.length, "book")} of the Arabic library
          </summary>
          <ul className="places books">
            {books.map((b) => (
              <li key={b.id}>
                <Link href={`/library/${b.first}`}>
                  <bdi lang="ar">{b.name}</bdi>
                </Link>
                <span className="soft">
                  <bdi lang="ar">{b.author}</bdi>
                  {b.died ? `, died ${b.died} AH` : ""}
                  {b.n > 1 && `, ${b.n} times`}
                </span>
              </li>
            ))}
          </ul>
        </details>
      )}
      {related.length > 0 && (
        <details>
          <summary>{plural(related.length, "other entry", "other entries")} on the same subject</summary>
          <p className="soft">Not the same narration: another part of the event, or something close to it told by someone else.</p>
          <Places items={related} />
        </details>
      )}
    </section>
  );
}
