import { useLayoutEffect, useRef, useState, type CSSProperties, type MouseEvent, type ReactNode } from "react";
import { Link, useLocation } from "wouter";
import type { Card, LibraryCard } from "../api";
import { Urdu, useTongue } from "./tongue";
import { ref, said, t, tx } from "../lang";
import { Arabic, En, Grade, KIND, Teller, gradedBy, listed, opening } from "./bits";

/** Long narrations are folded, and unfold in place. `short` stands in while folded. */
export function Fold({ children, short, lines }: { children: ReactNode; short?: ReactNode; lines: number }) {
  const [open, setOpen] = useState(false);
  const [long, setLong] = useState(false);
  const el = useRef<HTMLDivElement>(null);
  useLayoutEffect(() => {
    const n = el.current;
    if (!n || open) return;
    const look = () => setLong(n.scrollHeight > n.clientHeight + 4);
    look();
    const ro = new ResizeObserver(look);
    ro.observe(n);
    document.fonts?.ready.then(look);
    return () => ro.disconnect();
  }, [open]);
  return (
    <>
      <div ref={el} className={open ? "fold" : "fold shut"} style={{ "--lines": lines } as CSSProperties}>
        {(!open && short) || children}
      </div>
      {(long || open || !!short) && (
        <button className="link more" onClick={() => setOpen(!open)} aria-expanded={open}>
          {open ? t("Show less") : t("Show all of it")}
        </button>
      )}
    </>
  );
}

/** A click anywhere on a card opens it, unless it was on a link or the reader is selecting text. */
export function useOpen(href: string) {
  const [, go] = useLocation();
  return (e: MouseEvent) => {
    if ((e.target as HTMLElement).closest("a, button, summary") || getSelection()?.toString()) return;
    if (e.ctrlKey || e.metaKey) open(href, "_blank", "noreferrer");
    else go(href);
  };
}

export function Item({ card, arabic = false }: { card: Card; arabic?: boolean }) {
  const href = `/hadith/${card.slug}`;
  const tongue = useTongue();
  const urdu = tongue === "ur";
  const alone = tongue === "ar"; // who reads Arabic needs no translation
  return (
    <article className="item" onClick={useOpen(href)}>
      <p className="from">
        <span>
          {tx("From {who}", { who: <Teller card={card} /> })}
        </span>
        {card.type && KIND[card.type] && <span className="kind">{t(KIND[card.type])}</span>}
      </p>
      {urdu && card.ur ? (
        <Fold lines={6}>
          <Urdu>{card.ur.text}</Urdu>
        </Fold>
      ) : alone ? null : card.en ? (
        <Fold lines={6} short={card.focus ? <En>… {card.en.slice(card.focus)}</En> : undefined}>
          <En>
            {opening(card, card.en)}
            {card.en}
          </En>
        </Fold>
      ) : (
        !arabic && <p className="soft small">{t("Arabic only. There is no English translation of this one in our sources.")}</p>
      )}
      {urdu && !card.ur && card.en && <p className="soft small">{t("There is no Urdu translation of this one in our sources.")}</p>}
      {(arabic || alone || !(card.en || (urdu && card.ur))) && (
        <Fold lines={5}>
          <Arabic>{card.ar}</Arabic>
        </Fold>
      )}
      {card.notes.map((n) => (
        <p key={n} className="aside">
          {said(n)}
        </p>
      ))}
      {card.why && <p className="aside">{said(card.why)}</p>}
      <p className="ref">
        <Link href={href} className="open">
          {ref(card.label)}
        </Link>
        <Grade tier={card.tier}>{card.grade}</Grade>
        <span className="soft">{gradedBy(card)}</span>
        {!!card.also && (
          <span className="soft">
            {t("Also in {books}", { books: listed(card.also_in ?? []) })}
            {card.also > (card.also_in?.length ?? 0) && t(", {n} places in all", { n: card.also })}
          </span>
        )}
      </p>
    </article>
  );
}

export function LibraryItem({ card }: { card: LibraryCard }) {
  const href = `/library/${card.id}`;
  return (
    <article className="item" onClick={useOpen(href)}>
      <Fold lines={4}>
        <Arabic>{card.ar}</Arabic>
      </Fold>
      <p className="ref">
        <Link href={href} className="open">
          <bdi lang="ar">{card.book}</bdi>
          {t(", no. {n}", { n: card.no })}
        </Link>
        <Grade tier={card.tier}>{card.grade}</Grade>
        <span className="soft">
          <bdi lang="ar">{card.author}</bdi>
          {card.died ? t(", died {year}", { year: t("{ah} AH", { ah: card.died }) }) : ""}
        </span>
      </p>
    </article>
  );
}
