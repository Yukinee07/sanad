import { Component, useEffect, useLayoutEffect, useRef, useState, type ReactNode } from "react";
import { Link, Route, Switch, useLocation, useSearch } from "wouter";
import { rtl, speak, t, tongueNow } from "./lang";
import { SearchBox } from "./parts/SearchBox";
import { useTongue } from "./parts/tongue";
import { Fatwa, Fatwas } from "./pages/Fatwa";
import { Hadith } from "./pages/Hadith";
import { Home } from "./pages/Home";
import { Method } from "./pages/Method";
import { BookView, CollectionPage, Collections, LibraryPage, Narrator } from "./pages/Others";
import { Search } from "./pages/Search";
import { SITE } from "./site";

const seen = new Map<string, number>(); // how far down each visited page was
let goingBack = false;
history.scrollRestoration = "manual";
addEventListener("popstate", () => (goingBack = true));

/** The same question with another filter is still the same page. */
const samePage = (a: string, b: string) => {
  const [p, q] = [a, b].map((x) => new URL(x, location.origin));
  return p.pathname === "/search" && q.pathname === "/search" && p.searchParams.get("q") === q.searchParams.get("q");
};

/** New pages open at the top; Back returns to where the reader was. */
function useScroll(where: string, main: React.RefObject<HTMLElement | null>) {
  const first = useRef(true);
  const last = useRef(where);
  useLayoutEffect(() => {
    const stay = !first.current && last.current !== where && samePage(last.current, where);
    last.current = where;
    const back = goingBack;
    goingBack = false;
    const y = back ? (seen.get(where) ?? 0) : 0;
    let stop = false;
    if (y > 0) {
      const until = performance.now() + 2500;
      const tryIt = () => {
        if (stop) return;
        scrollTo(0, y);
        if (Math.abs(scrollY - y) > 4 && performance.now() < until) requestAnimationFrame(tryIt);
      };
      tryIt();
    } else if (!first.current && !stay) {
      scrollTo(0, 0);
      main.current?.focus({ preventScroll: true });
    }
    first.current = false;
    const note = () => seen.set(where, scrollY);
    addEventListener("scroll", note, { passive: true });
    return () => {
      stop = true;
      removeEventListener("scroll", note);
    };
  }, [where, main]);
}

function useTitle(path: string, search: string, tongue: string) {
  useEffect(() => {
    const q = new URLSearchParams(search).get("q");
    const name = path === "/search" && q ? q : path.startsWith("/how") ? t("How it works") : path === "/collections" ? t("The collections") : path === "/fatwas" ? t("Fatwas") : "";
    document.title = name ? `${name} | ${SITE.name}` : `${SITE.name}: ${t("search the hadith")}`;
    if (name || path === "/") return;
    // other pages take their title from their heading, at once or when it arrives
    const take = () => {
      const h = document.querySelector("main h1")?.textContent;
      if (h) document.title = `${h} | ${SITE.name}`;
      return !!h;
    };
    if (take()) return;
    const look = new MutationObserver(() => take() && look.disconnect());
    look.observe(document.body, { childList: true, subtree: true });
    return () => look.disconnect();
  }, [path, search, tongue]);
}

function Theme() {
  const dark = () => (document.documentElement.dataset.theme ?? (matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light")) === "dark";
  const [on, setOn] = useState(dark);
  return (
    <button
      className="plainbtn"
      onClick={() => {
        const next = dark() ? "light" : "dark";
        document.documentElement.dataset.theme = next;
        localStorage.setItem("theme", next);
        setOn(next === "dark");
      }}
    >
      {on ? t("Light") : t("Dark")}
      <span className="sr"> {t("colours")}</span>
    </button>
  );
}

/** A fault on one page must not leave the reader with a blank screen. */
class Guard extends Component<{ children: ReactNode }, { broken: boolean }> {
  state = { broken: false };
  static getDerivedStateFromError = () => ({ broken: true });
  render() {
    if (!this.state.broken) return this.props.children;
    return (
      <div className="trouble" role="alert">
        <h1>{t("This page could not be shown")}</h1>
        <p>{t("Something on it went wrong. The address may be damaged, or this is a fault of ours.")}</p>
        <p className="row">
          <a href="/">{t("Go to the search page")}</a>
        </p>
      </div>
    );
  }
}

const plain = (s: string) => {
  try {
    return decodeURIComponent(s);
  } catch {
    return s;
  }
};

export function App() {
  const [path] = useLocation();
  const search = useSearch();
  const main = useRef<HTMLElement>(null);
  useScroll(path + (search ? `?${search}` : ""), main);
  speak(useTongue());
  const tongue = tongueNow();
  useLayoutEffect(() => {
    document.documentElement.lang = tongue;
    document.documentElement.dir = rtl() ? "rtl" : "ltr";
  }, [tongue]);
  useTitle(path, search, tongue);
  const q = path === "/search" ? (new URLSearchParams(search).get("q") ?? "") : "";
  return (
    <>
      <a className="skip" href="#main">{t("Skip to the content")}</a>
      <header className="top">
        <Link href="/" className="mark" aria-label={t("{site}, home", { site: SITE.name })}>
          {SITE.name} <bdi lang="ar">{SITE.arabic}</bdi>
        </Link>
        {path !== "/" && <SearchBox value={q} />}
        <nav aria-label={t("Site")}>
          <Link href="/collections">{t("Collections")}</Link>
          <Link href="/fatwas">{t("Fatwas")}</Link>
          <Link href="/how-it-works">{t("How it works")}</Link>
          <Theme />
        </nav>
      </header>
      <main id="main" ref={main} tabIndex={-1}>
        <Guard key={path + tongue}>
        <Switch>
          <Route path="/" component={Home} />
          <Route path="/search" component={Search} />
          <Route path="/hadith/:slug">{(p) => <Hadith key={p.slug} slug={plain(p.slug)} />}</Route>
          <Route path="/narrator/:id">{(p) => <Narrator key={p.id} id={p.id} />}</Route>
          <Route path="/library/:id">{(p) => <LibraryPage key={p.id} id={p.id} />}</Route>
          <Route path="/fatwas" component={Fatwas} />
          <Route path="/fatwa/:body/:id">{(p) => <Fatwa key={p.body + p.id} body={p.body} id={plain(p.id)} />}</Route>
          <Route path="/collections" component={Collections} />
          <Route path="/collections/:cid">{(p) => <CollectionPage key={p.cid} cid={p.cid} />}</Route>
          <Route path="/collections/:cid/:book">{(p) => <BookView key={p.cid + p.book} cid={p.cid} book={p.book} />}</Route>
          <Route path="/how-it-works" component={Method} />
          <Route>
            <div className="trouble">
              <h1>{t("Nothing at this address")}</h1>
              <p>
                {t("The page may have moved.")} <Link href="/">{t("Go to the search page")}</Link>
              </p>
            </div>
          </Route>
        </Switch>
        </Guard>
      </main>
      <footer className="foot">
        <p>
          {t("{site} shows what the hadith say, how each was graded, and what scholars answered. It gives no rulings of its own.", { site: SITE.name })}{" "}
          <Link href="/how-it-works">{t("How it works, and where the texts come from")}</Link>
        </p>
        <p className="small">{t("AH counts the years of the Islamic calendar, from the Prophet's emigration to Madina in 622 CE.")}</p>
      </footer>
    </>
  );
}
