import { useEffect, useState, useSyncExternalStore } from "react";

export type Person = {
  id: number | string;
  name: string | null;
  full?: string | null;
  ar: string;
  band: "prophet" | "companion" | "reliable" | "truthful" | "acceptable" | "unknown" | "weak" | "rejected" | "gap";
  rank?: string;
  rank_ar?: string | null;
  death?: string | null;
  gap?: "irsal" | "inqita" | "taliq" | "mubham" | "unknown" | null;
  n?: number;
};
/** `id` is the place in the drawing, `rawi` the person: someone can stand in two places. */
export type TreeNode = Person & { depth: number; rawi: number };
export type TreeData = { nodes: TreeNode[]; edges: { from: number | string; to: number | string; n: number }[]; chains: number };
export type Routes = TreeData & { all: number; total: number; shown: number; pivot: number | string | null; companions: (Person & { routes: number })[] };

/** A translation made by a person. `of`: where the text stands, when it is that of the narration an anthology quotes. */
export type InUrdu = { text: string; of: string | null };
export type Card = {
  slug: string;
  label: string;
  coll: string;
  coll_name: string;
  book: string;
  chapter: string | null;
  narrator: string;
  en: string;
  ar: string;
  ur: InUrdu | null;
  tier: number;
  grade: string;
  basis: string;
  agree: boolean;
  type: "qudsi" | "marfu" | "mawquf" | "maqtu" | null;
  from: { id: number; name: string | null; ar: string }[];
  from_text: string | null; // who the English names, where no person in the library was matched
  graders: { by: string; label: string; cls: string | null; kind: "scholar" | "compiler" }[];
  said_by: { how: "sahih" | "hasan" | "part" | "weak" | "rejected"; by: string[] }[]; // the ruling that fits the group first
  why: string | null; // for an ungraded one: the reason
  notes: string[];
  also?: number;
  also_in?: string[];
  focus?: number;
};
export type LibraryCard = {
  id: number;
  book: string;
  author: string;
  died: number | null;
  no: number;
  ar: string;
  tier: number;
  grade: string;
  agree: boolean;
  type: Card["type"];
  graders: { by: string; ar: string; cls: string | null; edition: string }[];
  core: { slug: string; label: string } | null;
  group: number | null;
};
export type Quote = Pick<Card, "slug" | "label" | "tier" | "grade" | "from" | "from_text" | "narrator" | "agree" | "type" | "said_by" | "basis"> & {
  text: string;
  start: number;
  end: number;
  before: boolean;
  after: boolean;
  ar: string | null; // the narration in Arabic without its chain, for a question asked in Arabic
  ur: InUrdu | null;
};
export type TierBlock = { tier: number; key: string; name: string; gloss: string; count: number; items: Card[] };
export type Place = { slug: string; label: string; tier: number; grade: string };

/** A scholar's answer to someone who asked. It has no grading: it is an opinion. */
export type FatwaCard = {
  body: string;
  body_name: string;
  num: string;
  title: string;
  mufti: string | null;
  school: string | null;
  year: string | null;
  lang: "en" | "ur";
  linked: boolean; // the body does not let others publish its words, so they are read on its own site
  opening: string; // the first words of the answer itself, after the greetings
  more: boolean;
  url: string;
  cites: Place[];
  n_cites: number;
  own?: boolean; // it cites this very entry, not the same hadith in another collection
};
export type FatwaPage = FatwaCard & {
  date: string | null;
  topic: string | null;
  question: string | null;
  paras: { kind: "h" | "p"; segs: { t: string; q?: boolean; c?: number[] }[] }[];
  cited: (Card & { n: number; named: boolean })[];
  about: string | null;
  body_says: string;
  body_site: string;
  like: FatwaCard[];
  asks: string | null; // where a body says that its fatwas may not be published elsewhere
};
export type Body = { id: string; name: string; says: string; site: string; n: number; n_ur: number; cites: number; linked: boolean; asks: string | null };
/** Fatwas in one language. */
export type Fatwas = { lang: "en" | "ur"; count: number; items: FatwaCard[] };

export type SearchResult = {
  query: string;
  lang: "en" | "ar" | "other";
  translated: string; // a question in Malay, as a program put it into English
  total: number;
  confident: boolean;
  absent: string[]; // words of the question that no narration uses
  books: { coll: string; coll_name: string; book: number; en: string; ar: string; n: number }[]; // whole books on a one-word topic
  exact: Card | null;
  no_such: { coll: string; coll_name: string; num: string; last: number } | null; // a reference to a number the book does not have
  respelt: Record<string, string>; // words that were read in another spelling
  only: { id: string; name: string; about: string } | null; // the collection the question itself asks for
  closest_weak: Card | null; // the narration nearest to the question, when it is not an accepted one
  answer: Quote[];
  llm: boolean;
  tiers: TierBlock[];
  library: { count: number; more: boolean; items: LibraryCard[] };
  fatwas: Fatwas & { bodies: number; other: Fatwas & { bodies: number } }; // in the language of the question first
};
export type Seg = { t: string; r?: number };
export type Verdict = { tier: number; key: string; name: string; gloss: string; why?: string; agree: boolean };
export type Hadith = Card & {
  coll_name_ar: string;
  author: string;
  died: number | null;
  book_ar: string;
  book_no: number;
  chapter_ar: string | null;
  isnad: Seg[];
  matn: Seg[];
  verdict: Verdict;
  grades: { by: string; label: string; ar: string | null; cls: string | null; kind: "scholar" | "compiler"; edition: string | null }[];
  type_name: [string, string] | null;
  tree: TreeData | null;
  tree_how: string | null;
  tree_shared: boolean;
  source: { slug: string; label: string } | null;
  quoted_in: { slug: string; label: string }[];
  parallels: {
    collections: Place[];
    related: Place[];
    library: number;
    books: { id: number; name: string; author: string; died: number | null; n: number; first: number }[];
  };
  record: number | null;
  explanations: { id: number; lang: "en" | "ar"; title: string; text: string; benefits_ar: string[]; url: string }[];
  note_en: string | null; // the translator's footnotes
  elsewhere: { slug: string; label: string; narrator: string; en: string } | null; // the same narration in English, for an entry without
  points_to: { slug: string; label: string } | null; // the narration an entry with only another chain belongs to
  url: string | null;
  prev: { slug: string; label: string } | null;
  next: { slug: string; label: string } | null;
  fatwas: Fatwas & { other: Fatwas };
};
export type LibraryHadith = LibraryCard & {
  isnad: Seg[];
  matn: Seg[];
  tree: TreeData | null;
  tree_how: string | null;
  same: { slug: string; label: string; tier: number; grade: string; en: string }[];
  verdict: Verdict;
  type_name: [string, string] | null;
};
export type Narrator = Person & {
  alt: string | null;
  full_ar: string;
  birth: string | null;
  lived: string | null;
  died_in: string | null;
  tadlis: boolean;
  ikhtilat: boolean;
  teachers: (Person & { shared: number })[];
  students: (Person & { shared: number })[];
  n_teachers: number;
  n_students: number;
  said: { critic: string; died: number | null; ar: string }[];
  examples: Card[];
};
export type Collection = {
  id: string;
  name_en: string;
  name_ar: string;
  author_en: string;
  died_ah: number | null;
  kind: string;
  n: number;
  n_en: number;
  tiers: Record<string, number>;
};
export type Stats = {
  entries: number;
  english: number;
  collections: number;
  library: number;
  library_books: number;
  library_graded: number;
  chains: number;
  narrators: number;
  explanations: number;
  tiers: Record<string, number>;
};
export type BookPage = { coll: string; coll_name: string; book: number; en: string; ar: string; count: number; items: Card[] };
export type SummaryResult = {
  ok: boolean;
  error?: string;
  answered?: boolean;
  dropped?: number;
  points?: { statement: string; slug: string; label: string; grade: string; tier: number; quote: string }[];
};

export class ApiError extends Error {
  constructor(
    public status: number,
    message: string,
  ) {
    super(message);
  }
}

const cache = new Map<string, unknown>();

/** Where the engine is, when it runs at another address than the pages (deploy/README.md). */
const ENGINE = (import.meta.env.VITE_ENGINE ?? "").replace(/\/$/, "");
const PATIENCE = 5 * 60_000; // an engine that has slept needs a minute or two to start

let asleep = false;
const watchers = new Set<() => void>();
function setAsleep(v: boolean) {
  if (asleep === v) return;
  asleep = v;
  watchers.forEach((f) => f());
}
/** Is a request waiting for the engine to wake up? */
export const useAsleep = () => useSyncExternalStore((f) => (watchers.add(f), () => void watchers.delete(f)), () => asleep);

async function reach(url: string, init?: RequestInit): Promise<Response> {
  const since = Date.now();
  for (let tries = 0; ; tries++) {
    // What answers for a sleeping engine is not the engine: it sends no JSON, or nothing a page may read
    const res = await fetch(ENGINE + url, init).catch(() => null);
    const answered = !!res && (res.ok || !!res.headers.get("content-type")?.includes("json"));
    const up = answered || !ENGINE || (await fetch(`${ENGINE}/api/stats`, { cache: "no-store" }).then((r) => r.ok, () => false));
    setAsleep(!up);
    if (answered || !ENGINE || (up && tries > 0) || init?.signal?.aborted || !navigator.onLine || Date.now() - since > PATIENCE) {
      setAsleep(false);
      if (!res) throw new ApiError(0, "The site is not answering. Check your connection, then try again.");
      return res;
    }
    if (!up) await new Promise((f) => setTimeout(f, 4000));
  }
}

export async function get<T>(url: string, init?: RequestInit): Promise<T> {
  if (!init && cache.has(url)) return cache.get(url) as T;
  const res = await reach(url, init);
  if (!res.ok) {
    const body = (await res.json().catch(() => null)) as { detail?: unknown } | null;
    throw new ApiError(res.status, typeof body?.detail === "string" ? body.detail : `The server returned an error (${res.status}).`);
  }
  const data = (await res.json()) as T;
  if (!init) {
    cache.set(url, data);
    if (cache.size > 150) cache.delete(cache.keys().next().value!);
  }
  return data;
}

const kept = new Map<string, unknown>();

/** State that is still there when the reader comes back to the page. */
export function useKept<T>(key: string, first: T): [T, (v: T) => void] {
  const [v, set] = useState<T>(() => (kept.has(key) ? (kept.get(key) as T) : first));
  return [
    v,
    (x) => {
      kept.set(key, x);
      set(x);
    },
  ];
}

type State<T> = { url: string | null; data?: T; error?: ApiError };

/** Fetch on change of url. Anything already seen is shown at once, so Back is instant. */
export function useApi<T>(url: string | null): { data?: T; error?: ApiError; loading: boolean; retry: () => void } {
  const [state, setState] = useState<State<T>>({ url: null });
  const [turn, setTurn] = useState(0);
  const ready = url !== null && cache.has(url) ? (cache.get(url) as T) : undefined;
  useEffect(() => {
    if (url === null || cache.has(url)) return;
    let live = true;
    get<T>(url).then(
      (data) => live && setState({ url, data }),
      (error: ApiError) => live && setState({ url, error }),
    );
    return () => {
      live = false;
    };
  }, [url, turn]);
  const mine = state.url === url;
  const data = ready ?? (mine ? state.data : undefined);
  const error = data === undefined && mine ? state.error : undefined;
  return {
    data,
    error,
    loading: url !== null && data === undefined && error === undefined,
    retry: () => {
      setState({ url: null });
      setTurn((n) => n + 1);
    },
  };
}
