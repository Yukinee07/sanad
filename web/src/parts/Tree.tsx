import { useEffect, useLayoutEffect, useMemo, useRef, useState, type PointerEvent } from "react";
import { Link } from "wouter";
import type { TreeData, TreeNode } from "../api";
import { rtl, said, stop, t } from "../lang";
import { GAP, num, personName, year } from "./bits";
import { layout, through } from "./layout";

const BANDS: [TreeNode["band"], string][] = [
  ["companion", "Companion"],
  ["reliable", "Reliable"],
  ["truthful", "Truthful"],
  ["acceptable", "Acceptable with support"],
  ["unknown", "Little known"],
  ["weak", "Weak"],
  ["rejected", "Rejected"],
];
export const BAND = Object.fromEntries(BANDS) as Record<string, string>;

/** What the colours mean, for the people who are there. */
export function Legend({ bands }: { bands: Set<string> }) {
  return (
    <ul className="legend" aria-label={t("What the colours mean")}>
      {BANDS.filter(([b]) => bands.has(b)).map(([b, name]) => (
        <li key={b} className={`b-${b}`}>
          {t(name)}
        </li>
      ))}
    </ul>
  );
}

/** The people who passed a narration on, from its source down to the book. */
export function Tree({ data, pivot, label }: { data: TreeData; pivot?: number | string | null; label: string }) {
  const wide = useMemo(() => {
    const row = new Map<number, number>();
    for (const n of data.nodes) row.set(n.depth, (row.get(n.depth) ?? 0) + 1);
    return Math.max(...row.values()) > 6;
  }, [data]);
  // the boxes grow with the reader's text size
  const k = useMemo(() => parseFloat(getComputedStyle(document.documentElement).fontSize) / 18, []);
  const [w, h, gx, gy] = (wide ? [142, 78, 12, 46] : [172, 78, 18, 36]).map((n) => Math.round(n * k));
  const plan = useMemo(() => layout(data, w, h, gx, gy), [data, w, h, gx, gy]);
  const [picked, setPicked] = useState<string | null>(null);
  const lit = useMemo(() => (picked ? through(data, picked) : null), [data, picked]);
  const frame = useRef<HTMLDivElement>(null);
  const [zoom, setZoom] = useState(1);
  const centre = useRef<[number, number] | null>(null); // the point of the drawing that stays in the middle

  useEffect(() => {
    setPicked(null);
    const f = frame.current;
    if (!f) return;
    // the whole width when that is still readable, otherwise readable names round the top of the chain
    const z = Math.min(1, Math.max((f.clientWidth - 24) / plan.width, wide ? 0.8 : 0.85));
    const top = data.nodes.find((n) => n.depth === 0);
    const at = top && plan.at.get(String(top.id));
    centre.current = [at ? at.x + w / 2 : plan.width / 2, 0];
    setZoom(z);
  }, [plan, wide, data, w]);

  useLayoutEffect(() => {
    const f = frame.current;
    if (!f || !centre.current) return;
    const [x, y] = centre.current;
    f.scrollLeft = x * zoom - f.clientWidth / 2 + 12;
    f.scrollTop = y * zoom - (y ? f.clientHeight / 2 : 0);
    centre.current = null;
  }, [zoom, plan]);

  const scale = (by: number) => {
    const f = frame.current!;
    centre.current = [(f.scrollLeft + f.clientWidth / 2) / zoom, (f.scrollTop + f.clientHeight / 2) / zoom];
    setZoom(Math.min(1.8, Math.max(0.3, zoom * by)));
  };

  // With a mouse the drawing is dragged; a finger scrolls it already.
  const hold = useRef<{ x: number; y: number; left: number; top: number; moved: boolean } | null>(null);
  const down = (e: PointerEvent) => {
    if (e.pointerType !== "mouse" || e.button) return;
    const f = frame.current!;
    hold.current = { x: e.clientX, y: e.clientY, left: f.scrollLeft, top: f.scrollTop, moved: false };
  };
  const move = (e: PointerEvent) => {
    const s = hold.current;
    if (!s) return;
    const [dx, dy] = [e.clientX - s.x, e.clientY - s.y];
    if (!s.moved && Math.hypot(dx, dy) < 5) return;
    s.moved = true;
    const f = frame.current!;
    f.classList.add("held");
    f.scrollLeft = s.left - dx;
    f.scrollTop = s.top - dy;
  };
  const up = () => {
    frame.current?.classList.remove("held");
    if (hold.current?.moved) setTimeout(() => (hold.current = null), 0); // the click that ends a drag is not a choice
    else hold.current = null;
  };

  const node = picked ? data.nodes.find((n) => String(n.id) === picked) : undefined;
  const end = `after-${label.replace(/\W+/g, "-")}`;
  return (
    <figure className={wide ? "tree wide" : "tree"}>
      <a className="skip-in" href={`#${end}`}>{t("Skip past the chain")}</a>
      <div
        className="tree-frame"
        dir="ltr"
        ref={frame}
        tabIndex={0}
        role="group"
        aria-label={label}
        onPointerDown={down}
        onPointerMove={move}
        onPointerUp={up}
        onPointerLeave={up}
      >
        <div className="tree-size" style={{ width: plan.width * zoom, height: plan.height * zoom }}>
          <div className="tree-plane" style={{ width: plan.width, height: plan.height, transform: `scale(${zoom})` }}>
            <svg width={plan.width} height={plan.height} aria-hidden="true">
              {plan.lines.map((l) => (
                <path key={l.key} d={l.d} className={lit ? (lit.has(l.from) && lit.has(l.to) ? "on" : "off") : ""} />
              ))}
            </svg>
            {data.nodes.map((n) => {
              const id = String(n.id);
              const p = plan.at.get(id)!;
              const gap = n.gap ? GAP[n.gap] : null;
              const cls = ["node", `b-${n.band}`, picked === id && "picked", lit && !lit.has(id) && "off", pivot === n.id && "pivot"].filter(Boolean).join(" ");
              return (
                <button
                  key={id}
                  type="button"
                  className={cls}
                  style={{ left: p.x, top: p.y, width: w, height: h }}
                  aria-pressed={picked === id}
                  onClick={() => !hold.current?.moved && setPicked(picked === id ? null : id)}
                >
                  <span className="node-name" dir="auto" lang={!gap && (rtl() || !n.name) ? "ar" : undefined}>
                    {gap ? t(gap[0]) : personName(n)}
                  </span>
                  {!gap && n.band !== "prophet" && (
                    <span className="node-year" dir="auto">
                      {t(n.band === "acceptable" ? "Acceptable" : BAND[n.band])}
                      {n.death && t(", d. {ah} AH", { ah: n.death })}
                    </span>
                  )}
                </button>
              );
            })}
          </div>
        </div>
      </div>
      <figcaption className="person" aria-live="polite">
        {node ? <Person n={node} /> : <span className="soft">{t("Choose a name to see who they were and which routes pass through them.")}</span>}
      </figcaption>
      <div className="tree-foot" id={end} tabIndex={-1}>
        <Legend bands={new Set(data.nodes.map((n) => n.band))} />
        {plan.width > 420 && (
          <div className="zoom">
            <button className="btn quiet" onClick={() => scale(0.8)} aria-label={t("Make the chain smaller")}>{t("Smaller")}</button>
            <button className="btn quiet" onClick={() => scale(1.25)} aria-label={t("Make the chain larger")}>{t("Larger")}</button>
          </div>
        )}
      </div>
    </figure>
  );
}

function Person({ n }: { n: TreeNode }) {
  if (n.gap) return <p>{t(GAP[n.gap][1])}</p>;
  if (n.rawi === -1) return <p>{t("The narration is attributed to the Prophet Muhammad ﷺ.")}</p>;
  return (
    <>
      <p className="person-name">
        <strong>{rtl() ? personName(n) : (n.full ?? personName(n))}</strong>
        {!rtl() && <bdi lang="ar">{n.ar}</bdi>}
      </p>
      <p>
        {said(n.rank) + stop()}{n.death && ` ${t("Died {year}.", { year: year(n.death) })}`}
        {!!n.n && ` ${t("In the chains of {n} reports in the library.", { n: num(n.n) })}`}
      </p>
      <p>
        <Link href={`/narrator/${n.rawi}`}>{t("Open this narrator's page")}</Link>
      </p>
    </>
  );
}
