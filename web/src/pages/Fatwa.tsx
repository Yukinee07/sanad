import { Link } from "wouter";
import { useApi, type Body, type FatwaPage } from "../api";
import { stop, t, tx } from "../lang";
import { Trouble, Waiting, num, plural } from "../parts/bits";
import { FatwaItem, givenBy, script } from "../parts/Fatwa";
import { Item } from "../parts/Item";

/** One fatwa in the words of the body that gave it, with the narrations it cites beside it. */
export function Fatwa({ body, id }: { body: string; id: string }) {
  const { data: f, error, retry } = useApi<FatwaPage>(`/api/fatwa/${encodeURIComponent(body)}/${encodeURIComponent(id)}`);
  if (error) return <Trouble error={error} retry={retry} />;
  if (!f) return <Waiting what={t("Opening the fatwa")} />;
  const loose = f.cited.some((c) => !c.named);
  return (
    <article className="page opinion">
      <nav className="trail" aria-label={t("Where this is")}>
        <Link href="/fatwas">{t("Fatwas")}</Link>
        <span>{t(f.body_name)}</span>
      </nav>
      <header>
        <h1 {...script(f.lang)}>{f.title}</h1>
        <p className="soft">
          {t(f.body_name)}
          {givenBy(f) && (
            <>
              {stop()} <bdi>{givenBy(f)}</bdi>
            </>
          )}
        </p>
      </header>
      <p className="note" role="note">
        {tx("This is the opinion of {who}, given to the person who asked. Scholars can differ, and your own case may not be the same, so ask one you trust before you act on it.", { who: <bdi>{f.mufti ?? t(f.body_name)}</bdi> })}
      </p>
      <div className={!f.cited.length ? "" : f.linked ? "with-side unbound" : "with-side"}>
        <div className="reading">
          {f.linked && (
            <section>
              <p>
                {f.asks
                  ? tx("{body} {link} its fatwas to be published anywhere else, so the question and the answer are not copied here.", {
                      body: t(f.body_name),
                      link: (
                        <a href={f.asks} target="_blank" rel="noreferrer">
                          {t("does not allow")}
                        </a>
                      ),
                    })
                  : t("The fatwas of {body} are read on its own site, so the question and the answer are not copied here.", { body: t(f.body_name) })}{" "}
                {f.cited.length > 0 ? t("This page gives the title and the hadith that the answer quotes.") : t("This page gives the title.")}
              </p>
              <p>
                <a className="btn" href={f.url} target="_blank" rel="noreferrer">
                  {t("Read it at {site}", { site: new URL(f.url).hostname.replace("www.", "") })}
                </a>
              </p>
            </section>
          )}
          {f.question && (
            <section className="question" aria-labelledby="asked-h">
              <h2 id="asked-h">{t("What was asked")}</h2>
              {f.question.split(/\n\n+/).map((p, i) => (
                <p key={i} {...script(f.lang)}>
                  {p}
                </p>
              ))}
            </section>
          )}
          {!f.linked && <section aria-labelledby="answered-h">
            <h2 id="answered-h">{t("What was answered")}</h2>
            {f.paras.map((p, i) => {
              const inside = p.segs.map((s, k) =>
                s.q ? (
                  <span key={k}>
                    <mark>{s.t}</mark>
                    {s.c?.map((n) => (
                      <a key={n} className="mark-no" href={`#cited-${n}`} aria-label={t("Narration {n} in the list", { n })}>
                        {n}
                      </a>
                    ))}
                  </span>
                ) : (
                  <span key={k}>{s.t}</span>
                ),
              );
              return p.kind === "h" ? (
                <h3 key={i} {...script(f.lang)}>
                  {inside}
                </h3>
              ) : (
                <p key={i} {...script(f.lang)}>
                  {inside}
                </p>
              );
            })}
          </section>}
          {!f.linked && <p className="small soft">
            {tx(
              f.date
                ? "Reproduced word for word from {link}, dated {date}. Paragraphs were divided for reading, and the numbers after quotations are ours."
                : "Reproduced word for word from {link}. Paragraphs were divided for reading, and the numbers after quotations are ours.",
              {
                link: (
                  <a href={f.url} target="_blank" rel="noreferrer">
                    {t(f.body_name)}
                  </a>
                ),
                date: <bdi>{f.date}</bdi>,
              },
            )}
          </p>}
          {f.about && (
            <details>
              <summary>{t("About the author")}</summary>
              <p dir="auto">{f.about}</p>
            </details>
          )}
        </div>
        {f.cited.length > 0 && (
          <aside aria-labelledby="cited-h">
            <h2 id="cited-h">{f.cited.length === 1 ? t("The hadith it cites") : t("The {n} hadith it cites", { n: num(f.cited.length) })}</h2>
            <p className="small soft">
              {t("As our collections have them, with their gradings.")} {loose && t("Where the fatwa does not name the book, it says so.")}
            </p>
            <ol>
              {f.cited.map((c) => (
                <li key={c.slug} id={`cited-${c.n}`}>
                  <span className="mark-no" aria-hidden="true">
                    {c.n}
                  </span>
                  <Item card={c} />
                  {!c.named && <p className="small soft">{t("The fatwa does not name this book. These are its words as they stand here.")}</p>}
                </li>
              ))}
            </ol>
          </aside>
        )}
      </div>
      {f.like.length > 0 && (
        <section className="block" aria-labelledby="like-h">
          <h2 id="like-h">{t("What others answered to a similar question")}</h2>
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
      <h1>{t("Fatwas")}</h1>
      <p className="lede">
        {t("A fatwa is what a scholar answers when someone asks how to act.")}{" "}
        {total > 0 &&
          t("There are {n} here, from {b} bodies, in English and in Urdu, in the words in which they were published, or by title alone where a body does not allow more.", { n: num(total), b: data!.bodies.length })}
      </p>
      <ul className="bodies">
        {data?.bodies.map((b) => (
          <li key={b.id}>
            <h2>{t(b.name)}</h2>
            <p>{t(b.says) + stop()}</p>
            <p className="soft">
              {plural(b.n, "fatwa")}
              {b.n_ur > 0 && (b.n_ur === b.n ? t(", all in Urdu") : t(", {n} of them in Urdu", { n: num(b.n_ur) }))}{stop()} {t("{n} are tied to the hadith they cite.", { n: num(b.cites) })}{" "}
              {b.linked && (
                <>
                  {b.asks
                    ? tx("They are listed by title and open on its own site, because it {link} them to be published elsewhere.", {
                        link: (
                          <a href={b.asks} target="_blank" rel="noreferrer">
                            {t("does not allow")}
                          </a>
                        ),
                      })
                    : t("They are listed by title and open on its own site, where the answers are.")}{" "}
                </>
              )}
              <a href={b.site} target="_blank" rel="noreferrer">{t("Go to its site")}</a>
            </p>
          </li>
        ))}
      </ul>
      <section className="prose">
        <h2>{t("How to read them")}</h2>
        <p>
          {tx("A hadith is graded by its chain. A fatwa has none: it is an opinion, and scholars of the same standing can hold different ones. On house loans, for example, {one} what {two}. So none of them is graded or put above another here, and the narrations they rest on are shown with their gradings.", {
            one: <Link href="/fatwa/daralifta/5875">{t("Egypt’s Dar al-Ifta permits")}</Link>,
            two: <Link href="/fatwa/islamqa/159213">{t("Islam Q&A forbids")}</Link>,
          })}
        </p>
      </section>
    </div>
  );
}
