import { Fragment, type ReactNode } from "react";
import type { Tongue } from "./parts/tongue";
import { WORDS } from "./words";

/** The words of the interface in the language the visitor chose. The English stands in the code
 *  and is the key to the others (words.ts), so a missing one is shown in English. */
const AT = { ar: 0, ur: 1, ms: 2 } as const;
let now: Tongue = "en";

/** Set by the frame of the page before anything in it is drawn. */
export const speak = (t: Tongue | null) => void (now = t ?? "en");
export const tongueNow = () => now;
export const rtl = () => now === "ar" || now === "ur";
/** What ends a sentence. */
export const stop = () => (now === "ur" ? "۔" : ".");
export const ENGLISH = { lang: "en", dir: "ltr" } as const;

const look = (s: string) => (now === "en" ? s : (WORDS[s]?.[AT[now]] ?? s));

/** t("Show all {n}", { n: 12 }) */
export const t = (s: string, v: Record<string, string | number> = {}) => look(s).replace(/\{(\w+)\}/g, (m, k: string) => (k in v ? String(v[k]) : m));

/** The same with links and other elements in the gaps. */
export const tx = (s: string, v: Record<string, ReactNode>) => look(s).split(/\{(\w+)\}/).map((p, i) => <Fragment key={i}>{i % 2 ? v[p] : p}</Fragment>);

const GAPS = Object.keys(WORDS)
  .filter((k) => k.includes("{coll}"))
  .map((k) => [new RegExp(`^${k.replace(/[.*+?^$()|[\]\\]/g, "\\$&").replace("{coll}", "(.+?)")}$`), k] as const);

function sentence(s: string): string {
  if (WORDS[s]) return t(s);
  for (const [rx, k] of GAPS) {
    const m = rx.exec(s);
    if (m) return t(k, { coll: ref(m[1]) });
  }
  return s;
}

/** What the server says in English sentences. */
export const said = (s = "") => (now === "en" || WORDS[s] ? t(s) : s.split(/(?<=\.) (?=[A-Z])/).map(sentence).join(" "));

const BOOKS = ["Sahih al-Bukhari", "Sahih Muslim", "Sunan Abi Dawud", "Jami' al-Tirmidhi", "Sunan al-Nasa'i", "Sunan Ibn Majah", "Muwatta Malik", "Musnad Ahmad", "Sunan al-Darimi", "Al-Adab al-Mufrad",
  "Al-Shama'il al-Muhammadiyya", "Riyad al-Salihin", "Bulugh al-Maram", "Mishkat al-Masabih", "Forty Hadith of al-Nawawi", "Forty Hadith Qudsi", "Forty Hadith of Shah Waliullah"];

/** "Sahih Muslim 2551a": the name of the book in the script of the reader. The number keeps its own direction. */
export function ref(label: string): string {
  if (!rtl()) return label;
  const book = BOOKS.find((b) => label === b || label.startsWith(`${b} `) || label.startsWith(`${b},`));
  if (!book) return label;
  const rest = label.slice(book.length).replace(/, Book (\S+), Hadith (\S+)/, (_, b, h) => t(", Book {b}, Hadith {h}", { b, h })).replace(/, entry (\S+)/, (_, n) => t(", entry {n}", { n }));
  return t(book) + rest.replace(/\d+[a-z]*/g, "\u200e$&\u200e");
}
