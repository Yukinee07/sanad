import { useEffect, useRef, useState } from "react";
import { useLocation, useSearch } from "wouter";
import { t } from "../lang";
import { TONGUES, Tongues, useTongue } from "./tongue";

export function SearchBox({ value = "", big = false, focus = false }: { value?: string; big?: boolean; focus?: boolean }) {
  const [q, setQ] = useState(value);
  const [path, go] = useLocation();
  const now = useSearch();
  const box = useRef<HTMLInputElement>(null);
  const tongue = useTongue();
  const [missing, setMissing] = useState(false);
  useEffect(() => setQ(value), [value]);
  useEffect(() => {
    if (focus && matchMedia("(pointer: fine)").matches) box.current?.focus();
    const key = (e: KeyboardEvent) => {
      const t = e.target as HTMLElement;
      if (e.key === "/" && !e.ctrlKey && !e.metaKey && !/^(INPUT|TEXTAREA|SELECT)$/.test(t.tagName)) {
        e.preventDefault();
        box.current?.focus();
        box.current?.select();
      }
    };
    addEventListener("keydown", key);
    return () => removeEventListener("keydown", key);
  }, [focus]);
  return (
    <div className={big ? "asking big" : "asking"}>
    <Tongues missing={missing && !tongue} />
    {missing && !tongue && (
      <p className="small choose" role="alert">{t("Choose your language first, then search.")}</p>
    )}
    <form
      className={big ? "search big" : "search"}
      role="search"
      action="/search"
      onSubmit={(e) => {
        e.preventDefault();
        const s = q.trim();
        if (!s) return box.current?.focus();
        if (!tongue) return setMissing(true);
        box.current?.blur();
        // filters that were chosen stay on for the next question
        const p = new URLSearchParams(path === "/search" ? now : "");
        p.set("q", s);
        p.set("lang", tongue);
        go(`/search?${p}`);
      }}
    >
      <label className="sr" htmlFor={big ? "q-big" : "q"}>{t("Ask a question or type a few words")}</label>
      <input
        ref={box}
        id={big ? "q-big" : "q"}
        name="q"
        type="search"
        dir={q || (tongue !== "ar" && tongue !== "ur") ? "auto" : "rtl"}
        autoComplete="off"
        enterKeyHint="search"
        maxLength={2000}
        placeholder={TONGUES.find((t) => t.id === tongue)?.ask ?? "Choose a language, then ask"}
        value={q}
        onChange={(e) => setQ(e.target.value)}
      />
      <button type="submit" className="btn">{t("Search")}</button>
    </form>
    </div>
  );
}
