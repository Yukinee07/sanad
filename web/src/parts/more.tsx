import { useEffect, useRef, useState } from "react";
import { useKept, type ApiError } from "../api";
import { t } from "../lang";
import { num } from "./bits";

/** "Show more": the button says how many, and the keyboard lands on the first new one. */
export function useMore<T>(key: string, count: number, base: T[], load: (offset: number) => Promise<{ items: T[] }>) {
  const [extra, setExtra] = useKept<T[]>(key, []);
  const [busy, setBusy] = useState(false);
  const [failed, setFailed] = useState<ApiError | null>(null);
  const list = useRef<HTMLDivElement>(null);
  const jump = useRef(-1);
  const items = [...base, ...extra];
  useEffect(() => {
    if (jump.current >= 0) list.current?.querySelectorAll<HTMLElement>("a.open")[jump.current]?.focus({ preventScroll: true });
    jump.current = -1;
  }, [extra]);
  const left = count - items.length;
  const more = async () => {
    setBusy(true);
    setFailed(null);
    try {
      const r = await load(items.length);
      jump.current = items.length;
      setExtra([...extra, ...r.items]);
    } catch (e) {
      setFailed(e as ApiError);
    }
    setBusy(false);
  };
  const button = (step: number) =>
    left > 0 && (
      <>
        {failed && <p role="alert">{t(failed.message)}</p>}
        <button className="btn quiet" onClick={more} disabled={busy}>
          {busy ? t("Loading") : left <= step ? (left === 1 ? t("Show the last one") : t("Show the other {n}", { n: left })) : t("Show {n} more, {left} left", { n: step, left: num(left) })}
        </button>
      </>
    );
  return { items, list, button };
}
