import { Link } from "wouter";
import { useApi, type Body, type FatwaPage } from "../api";
import { Trouble, Waiting, num, plural } from "../parts/bits";
import { FatwaItem, givenBy, script } from "../parts/Fatwa";
import { Item } from "../parts/Item";

/** One fatwa in the words of the body that gave it, with the narrations it cites beside it. */
export function Fatwa({ body, id }: { body: string; id: string }) {
  const { data: f, error, retry } = useApi<FatwaPage>(`/api/fatwa/${encodeURIComponent(body)}/${encodeURIComponent(id)}`);
  if (error) return <Trouble error={error} retry={retry} />;
  if (!f) return <Waiting what="Opening the fatwa" />;
  const loose = f.cited.some((c) => !c.named);
  return (
    <article className="page opinion">
      <nav className="trail" aria-label="Where this is">
        <Link href="/fatwas">Fatwas</Link>
        <span>{f.body_name}</span>
      </nav>
      <header>
        <h1 {...script(f.lang)}>{f.title}</h1>
        <p className="soft">
          {f.body_name}
          {givenBy(f) && `. ${givenBy(f)}`}
        </p>
      </header>
      <p className="note" role="note">
        This is the opinion of {f.mufti ?? f.body_name}, given to the person who asked. Scholars can differ, and your own case may not be the same, so ask one you trust before you act on it.
      </p>
      <div className={!f.cited.length ? "" : f.linked ? "with-side unbound" : "with-side"}>
        <div className="reading">
          {f.linked && (
            <section>
              <p>
                {f.asks ? (
                  <>
                    {f.body_name} <a href={f.asks} target="_blank" rel="noreferrer">does not allow</a> its fatwas to be published anywhere else,
                  </>
                ) : (
                  <>The fatwas of {f.body_name} are read on its own site,</>
                )}{" "}
                so the question and the answer are not copied here. This page gives the title{f.cited.length > 0 && " and the hadith that the answer quotes"}.
              </p>
              <p>
                <a className="btn" href={f.url} target="_blank" rel="noreferrer">
                  Read it at {new URL(f.url).hostname.replace("www.", "")}
                </a>
              </p>
            </section>
          )}
          {f.question && (
            <section className="question" aria-labelledby="asked-h">
              <h2 id="asked-h">What was asked</h2>
              {f.question.split(/\n\n+/).map((p, i) => (
                <p key={i} {...script(f.lang)}>
                  {p}
                </p>
              ))}
            </section>
          )}
          {!f.linked && <section aria-labelledby="answered-h">
            <h2 id="answered-h">What was answered</h2>
            {f.paras.map((p, i) => {
              const inside = p.segs.map((s, k) =>
                s.q ? (
                  <span key={k}>
                    <mark>{s.t}</mark>
                    {s.c?.map((n) => (
                      <a key={n} className="mark-no" href={`#cited-${n}`} aria-label={`Narration ${n} in the list`}>
                        {n}
                      </a>
                    ))}
                  </span>
                ) : (
                  <span key={k}>{s.t}</span>
                ),
              );
              return p.kind === "h" ? (
                <h3 key={i}>{inside}</h3>
              ) : (
                <p key={i} {...script(f.lang)}>
                  {inside}
                </p>
              );
            })}
          </section>}
          {!f.linked && <p className="small soft">
            Reproduced word for word from{" "}
            <a href={f.url} target="_blank" rel="noreferrer">
              {f.body_name}
            </a>
            {f.date && `, dated ${f.date}`}. Paragraphs were divided for reading, and the numbers after quotations are ours.
          </p>}
          {f.about && (
            <details>
              <summary>About the author</summary>
              <p>{f.about}</p>
            </details>
          )}
        </div>
        {f.cited.length > 0 && (
          <aside aria-labelledby="cited-h">
            <h2 id="cited-h">{f.cited.length === 1 ? "The hadith it cites" : `The ${num(f.cited.length)} hadith it cites`}</h2>
            <p className="small soft">
              As our collections have them, with their gradings. {loose && "Where the fatwa does not name the book, it says so."}
            </p>
            <ol>
              {f.cited.map((c) => (
                <li key={c.slug} id={`cited-${c.n}`}>
                  <span className="mark-no" aria-hidden="true">
                    {c.n}
                  </span>
                  <Item card={c} />
                  {!c.named && <p className="small soft">The fatwa does not name this book. These are its words as they stand here.</p>}
                </li>
              ))}
            </ol>
          </aside>
        )}
      </div>
      {f.like.length > 0 && (
        <section className="block" aria-labelledby="like-h">
          <h2 id="like-h">What others answered to a similar question</h2>
          <div className="fatwas">
            {f.like.map((x) => (
              <FatwaItem key={x.body + x.num} card={x} />
            ))}
          </div>
        </section>
      )}
    </article>
  );
}

/** Who gave them, and how many there are. */
export function Fatwas() {
  const { data, error, retry } = useApi<{ bodies: Body[] }>("/api/fatwas");
  if (error) return <Trouble error={error} retry={retry} />;
  const total = data?.bodies.reduce((n, b) => n + b.n, 0) ?? 0;
  return (
    <div className="page">
      <h1>Fatwas</h1>
      <p className="lede">
        A fatwa is what a scholar answers when someone asks how to act. {total > 0 && `There are ${num(total)} here, from ${data!.bodies.length} bodies, in English and in Urdu, in the words in which they were published, or by title alone where a body does not allow more.`}
      </p>
      <ul className="bodies">
        {data?.bodies.map((b) => (
          <li key={b.id}>
            <h2>{b.name}</h2>
            <p>{b.says}.</p>
            <p className="soft">
              {plural(b.n, "fatwa")}
              {b.n_ur > 0 && (b.n_ur === b.n ? " in Urdu" : `, ${num(b.n_ur)} of them in Urdu`)}. {num(b.cites)} are tied to the hadith they cite.{" "}
              {b.linked && (
                <>
                  They are listed by title and open on its own site,{" "}
                  {b.asks ? (
                    <>
                      because it <a href={b.asks} target="_blank" rel="noreferrer">does not allow</a> them to be published elsewhere.
                    </>
                  ) : (
                    "where the answers are."
                  )}{" "}
                </>
              )}
              <a href={b.site} target="_blank" rel="noreferrer">
                Go to its site
              </a>
            </p>
          </li>
        ))}
      </ul>
      <section className="prose">
        <h2>How to read them</h2>
        <p>
          A hadith is graded by its chain. A fatwa has none: it is an opinion, and scholars of the same standing can hold different ones. On house loans, for example, <Link href="/fatwa/daralifta/5875">Egypt’s Dar al-Ifta permits</Link> what <Link href="/fatwa/islamqa/159213">Islam Q&A forbids</Link>. So none of them is graded or put above another here, and the narrations they rest on are shown with their gradings.
        </p>
      </section>
    </div>
  );
}
