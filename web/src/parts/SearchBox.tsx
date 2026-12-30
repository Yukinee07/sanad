import { useEffect, useRef, useState } from "react";
import { useLocation, useSearch } from "wouter";

export function SearchBox({ value = "", big = false, focus = false }: { value?: string; big?: boolean; focus?: boolean }) {
  const [q, setQ] = useState(value);
  const [path, go] = useLocation();
  const now = useSearch();
  const box = useRef<HTMLInputElement>(null);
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
    <form
      className={big ? "search big" : "search"}
      role="search"
      action="/search"
      onSubmit={(e) => {
        e.preventDefault();
        const s = q.trim();
        if (!s) return box.current?.focus();
        box.current?.blur();
        // filters that were chosen stay on for the next question
        const p = new URLSearchParams(path === "/search" ? now : "");
        p.set("q", s);
        go(`/search?${p}`);
      }}
    >
      <label className="sr" htmlFor={big ? "q-big" : "q"}>
        Ask a question or type a few words
      </label>
      <input
        ref={box}
        id={big ? "q-big" : "q"}
        name="q"
        type="search"
        dir="auto"
        autoComplete="off"
        enterKeyHint="search"
        maxLength={2000}
        placeholder={big ? "Ask in English, Arabic or your own language" : "Ask a question"}
        value={q}
        onChange={(e) => setQ(e.target.value)}
      />
      <button type="submit" className="btn">
        Search
      </button>
    </form>
  );
}
