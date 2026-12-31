import { useSyncExternalStore, type ReactNode } from "react";
import { useLocation, useSearch } from "wouter";
import { t } from "../lang";

/** The language a visitor asks in, and reads in where there is a translation. */
export type Tongue = "ar" | "en" | "ur" | "ms";
export const TONGUES: { id: Tongue; name: string; ask: string }[] = [
  { id: "ar", name: "العربية", ask: "اكتب سؤالك بالعربية" },
  { id: "en", name: "English", ask: "Ask in English" },
  { id: "ur", name: "اردو", ask: "اپنا سوال اردو میں لکھیں" },
  { id: "ms", name: "Bahasa Melayu", ask: "Tanya dalam Melayu atau Manglish" },
];
export const isTongue = (s: string | null): s is Tongue => TONGUES.some((t) => t.id === s);

const watchers = new Set<() => void>();
const kept = () => {
  const s = localStorage.getItem("tongue");
  return isTongue(s) ? s : null;
};

/** Nothing until the visitor has chosen. The address of a search names its language, and comes first. */
export function useTongue(): Tongue | null {
  const chosen = useSyncExternalStore((f) => (watchers.add(f), () => void watchers.delete(f)), kept);
  const [path] = useLocation();
  const named = new URLSearchParams(useSearch()).get("lang");
  return path === "/search" && isTongue(named) ? named : chosen;
}

export function choose(t: Tongue) {
  localStorage.setItem("tongue", t);
  watchers.forEach((f) => f());
}

export function Tongues({ missing = false }: { missing?: boolean }) {
  const now = useTongue();
  const [path, go] = useLocation();
  const search = useSearch();
  const pick = (t: Tongue) => {
    choose(t);
    if (path !== "/search") return;
    const p = new URLSearchParams(search);
    if (!p.get("q")) return;
    p.set("lang", t);
    go(`/search?${p}`, { replace: true });
  };
  return (
    <fieldset className={missing ? "tongues missing" : "tongues"}>
      <legend className="sr">{t("Language")}</legend>
      {TONGUES.map((x) => (
        <button key={x.id} type="button" lang={x.id} aria-pressed={now === x.id} onClick={() => pick(x.id)}>
          {x.name}
        </button>
      ))}
    </fieldset>
  );
}

export const Urdu = ({ children }: { children: ReactNode }) => (
  <p className="told ur" lang="ur" dir="rtl">
    {children}
  </p>
);
