import type { ReactNode } from "react";
import { Link } from "wouter";
import { ENGLISH, rtl, said, t, tongueNow } from "../lang";
import { useAsleep, type ApiError, type Card, type Person, type Seg } from "../api";

/** A grading, always as words, with the line style used for it on the thread. */
export function Grade({ tier, children }: { tier: number; children: ReactNode }) {
  return (
    <span className={`grade g${tier}`}>
      <svg viewBox="0 0 22 8" width="22" height="8" aria-hidden="true">
        {tier === 3 ? (
          <>
            <path d="M1 2h20" />
            <path d="M1 6h20" />
          </>
        ) : (
          <path d="M1 4h20" />
        )}
      </svg>
      {typeof children === "string" ? said(children) : children}
    </span>
  );
}

/** A translation in English keeps its direction on a page that runs the other way. */
export const En = ({ children, className = "en" }: { children: ReactNode; className?: string }) => (
  <p className={className} {...ENGLISH}>
    {children}
  </p>
);

export function Arabic({ children, className = "" }: { children: ReactNode; className?: string }) {
  return (
    <p className={`ar ${className}`} lang="ar" dir="rtl">
      {children}
    </p>
  );
}

/** Arabic text in which each narrator of the chain can be opened. */
export function Linked({ segs }: { segs: Seg[] }) {
  return (
    <>
      {segs.map((s, i) =>
        s.r === undefined ? (
          <span key={i}>{s.t}</span>
        ) : (
          <Link key={i} href={`/narrator/${s.r}`} className="rawi">
            {s.t}
          </Link>
        ),
      )}
    </>
  );
}

export const personName = (p: Pick<Person, "name" | "ar">) => (rtl() ? p.ar || p.name! : (p.name ?? p.ar));

/** Who told it. Someone the English names but the library does not know is named without a link. */
export function Teller({ card }: { card: Pick<Card, "from" | "from_text"> }) {
  if (card.from.length)
    return (
      <>
        {card.from.map((p, i) => (
          <span key={p.id}>
            {i > 0 && (i === card.from.length - 1 ? t(" and ") : ", ")}
            <Link href={`/narrator/${p.id}`}>{personName(p)}</Link>
          </span>
        ))}
      </>
    );
  return <>{card.from_text ? <bdi>{card.from_text}</bdi> : t("someone our sources do not identify")}</>;
}

/** Some translations begin in the middle of a sentence ("that the Messenger of Allah said"),
 *  after the narrator's name. The opening words are put back in front of those. */
export const opening = (c: Pick<Card, "narrator">, text: string) => (c.narrator && /^[^\p{L}]*\p{Ll}/u.test(text) ? `${c.narrator} ` : "");

export const GAP: Record<string, [string, string]> = {
  irsal: ["Companion not named", "The next narrator down reports this from the Prophet without saying who told them (mursal)."],
  inqita: ["Break in the chain", "Someone is missing here, or the two did not meet (munqati')."],
  taliq: ["Start of chain left out", "The compiler left out the start of his own chain (mu'allaq)."],
  mubham: ["Unnamed narrator", "The text refers to this person without naming them."],
  unknown: ["Unidentified narrator", "This person could not be identified."],
};

/** "Al-Albani" or "Al-Albani and Zubair Ali Zai" */
export function listed(names: string[]): string {
  const u = [...new Set(names)].map((n) => t(n));
  return u.length < 2 ? (u[0] ?? "") : `${u.slice(0, -1).join(", ")}${t(" and ")}${u.at(-1)}`;
}

const RULING = { sahih: "Sahih", hasan: "Hasan", part: "accepted in part", weak: "Da'if", rejected: "very weak or fabricated" } as const;
const OF_GROUP: Record<number, keyof typeof RULING> = { 1: "sahih", 2: "hasan", 4: "weak", 5: "rejected" };

/** Follows the name of the group: "Sahih" + "according to Al-Albani; Hasan according to Zubair Ali Zai".
 *  Every scholar is named beside the ruling they gave, never another. */
export function gradedBy(c: Pick<Card, "basis" | "said_by" | "tier">): string {
  if (c.basis === "consensus") return t("by scholarly agreement");
  if (c.basis === "compiler") return t("in al-Tirmidhi's own remark");
  const own = OF_GROUP[c.tier];
  const parts = c.said_by.map((s) => (s.how === own ? t("according to {who}", { who: listed(s.by) }) : t("{ruling} according to {who}", { ruling: t(RULING[s.how]), who: listed(s.by) })));
  if (c.tier === 1 && (c.basis === "source" || c.basis === "attributed")) parts.unshift(t("by agreement, as it is in al-Bukhari or Muslim"));
  return parts.join("; ");
}

export const KIND: Record<string, string> = {
  qudsi: "Hadith Qudsi",
  mawquf: "A Companion's own words or actions",
  maqtu: "From a later generation, not the Prophet",
};

const first = (s: string) => Number(/\d+/.exec(s)?.[0]);
/** 256 AH -> "256 AH (about 870 CE)" */
export function year(ah: number | string): string {
  const n = typeof ah === "number" ? ah : first(ah);
  return n ? t("{ah} AH (about {ce} CE)", { ah, ce: Math.round(n * 0.970224 + 621.58) }) : t("{ah} AH", { ah });
}

export function Trouble({ error, retry, inline = false }: { error: ApiError; retry?: () => void; inline?: boolean }) {
  const again = retry && error.status !== 404 && (
    <button className="btn quiet" onClick={retry}>{t("Try again")}</button>
  );
  if (inline)
    return (
      <div className="row" role="alert">
        <p>{t(error.message)}</p>
        {again}
      </div>
    );
  return (
    <div className="trouble" role="alert">
      <h1>{error.status === 404 ? t("Nothing at this address") : t("This page could not be loaded")}</h1>
      <p>{t(error.message)}</p>
      <p className="row">
        {again}
        <Link href="/">{t("Go to the search page")}</Link>
      </p>
    </div>
  );
}

export function Waiting({ what }: { what: string }) {
  const asleep = useAsleep();
  return (
    <div className="waiting" role="status">
      <span className="beads" aria-hidden="true">
        <i />
        <i />
        <i />
      </span>
      {asleep ? t("Nobody has searched for a while, so the search is starting up. This takes a minute or two.") : what}
    </div>
  );
}

export const num = (n: number) => n.toLocaleString("en");
export const plural = (n: number, one: string, many = `${one}s`) => (tongueNow() === "en" ? `${num(n)} ${n === 1 ? one : many}` : t(`{n} ${many}`, { n: num(n) }));
