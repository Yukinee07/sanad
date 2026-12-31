import { Link } from "wouter";
import type { FatwaCard, Place } from "../api";
import { ENGLISH, ref, t } from "../lang";
import { Grade } from "./bits";
import { useOpen } from "./Item";

export const fatwaHref = (f: Pick<FatwaCard, "body" | "num">) => `/fatwa/${f.body}/${encodeURIComponent(f.num)}`;

/** Who gave it: the scholar where one signed it, the school it follows, the year. */
export const givenBy = (f: Pick<FatwaCard, "mufti" | "school" | "year">) => [f.mufti, f.school && t(`${f.school} school`), f.year].filter(Boolean).join(", ");

export const TONGUE = { en: "English", ur: "Urdu" };

/** Urdu runs from right to left, in a script of its own. */
export const script = (lang: FatwaCard["lang"], more = "") => (lang === "ur" ? { lang, dir: "rtl" as const, className: `${more} ur`.trim() } : { ...ENGLISH, className: more || undefined });

function Cites({ places, all }: { places: Place[]; all: number }) {
  return (
    <p className="ref">
      <span className="soft">{t("Cites")}</span>
      {places.map((p) => (
        <span key={p.slug} className="cite">
          <Link href={`/hadith/${p.slug}`}>{ref(p.label)}</Link>
          <Grade tier={p.tier}>{p.grade}</Grade>
        </span>
      ))}
      {all > places.length && <span className="soft">{t("and {n} more", { n: all - places.length })}</span>}
    </p>
  );
}

/** An opinion, so it carries no grading of its own, only that of the narrations it cites. */
export function FatwaItem({ card, note }: { card: FatwaCard; note?: string }) {
  const href = fatwaHref(card);
  const by = givenBy(card);
  return (
    <article className="fatwa" onClick={useOpen(href)}>
      <p className="by">
        <strong>{t(card.body_name)}</strong>
        {by && <span className="soft"><bdi>{by}</bdi></span>}
      </p>
      <h3 {...script(card.lang)}>
        <Link href={href} className="open">
          {card.title}
        </Link>
      </h3>
      {card.linked ? (
        <p className="small soft">{t("The answer is on its own site.")}</p>
      ) : (
        <p {...script(card.lang, "en")}>
          {card.opening}
          {card.more && " …"}
        </p>
      )}
      {note && <p className="small soft">{note}</p>}
      {card.n_cites > 0 && <Cites places={card.cites} all={card.n_cites} />}
    </article>
  );
}
