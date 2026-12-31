"""The web server: a small JSON API and the built site."""

from __future__ import annotations

import os
import re
from contextlib import asynccontextmanager
from functools import lru_cache
from pathlib import Path

from fastapi import FastAPI, HTTPException, Path as InPath, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import FileResponse, JSONResponse

from app import answer, detail, fatwas, llm, store
from app.search import Engine
from app.text import clean_question, locate, passages

DIST = store.ROOT / "web" / "dist"
FRAMES = "".join(f" {a}" for a in os.environ.get("HADITH_FRAMES", "").split())  # other sites that may show this one inside a page of theirs
MOST = 2**53  # no number in the data comes near this, and SQLite can hold it
PAGE = 10
engine: Engine | None = None


@asynccontextmanager
async def lifespan(_: FastAPI):
    global engine
    engine = Engine()
    engine.search("prayer")  # warm the models so the first visitor does not wait
    yield


app = FastAPI(title="Hadith search", docs_url=None, redoc_url=None, openapi_url="/api/openapi.json", lifespan=lifespan)
app.add_middleware(GZipMiddleware, minimum_size=1200)
if PAGES := [a.strip().rstrip("/") for a in os.environ.get("HADITH_PAGES", "").split(",") if a.strip()]:  # the pages are at another address than this engine
    app.add_middleware(CORSMiddleware, allow_origins=PAGES, allow_methods=["GET", "POST"], allow_headers=["content-type"], max_age=86400)


@app.middleware("http")
async def headers(request, call_next):
    asker = request.headers.get("origin", "")
    if PAGES and asker and asker not in PAGES and asker.split("://")[-1] != request.headers.get("host"):
        return JSONResponse({"detail": "This engine answers its own pages only"}, 403)
    res = await call_next(request)
    res.headers["X-Content-Type-Options"] = "nosniff"
    res.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    res.headers["Content-Security-Policy"] = (
        "default-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; font-src 'self'; script-src 'self'; frame-ancestors 'self'" + FRAMES + "; base-uri 'self'; form-action 'self'"
    )
    if request.url.path.startswith("/assets/") and res.status_code == 200:
        res.headers["Cache-Control"] = "public, max-age=31536000, immutable"
    return res


def _pick(items, colls: set[str], prophetic: bool):
    for x in items:
        i = x["id"]
        if colls:
            # a filter on a collection shows that collection's own version
            own = [k for j in (i, *x["also"]) for k in (j, *engine.copies.get(j, ())) if engine.coll[k] in colls]
            if not own:
                continue
            i = min(own, key=lambda j: (bool(engine.note[j]), int(engine.tier[j]), j))
        if prophetic and engine.type_no[i] not in (0, 1):  # also leaves out those whose speaker is not known
            continue
        yield {**x, "id": i, "part": x["part"] if i == x["id"] else 0, "tier": int(engine.tier[i]), "also": [j for j in (x["id"], *x["also"]) if j != i]}


def _shown(res, colls, prophetic: bool) -> list[dict]:
    """The results after the filters. "Hadith in Bukhari about prayer" is a filter too."""
    return list(_pick(res.items, set(colls) or {res.only} - {""}, prophetic))


def _list_item(x) -> dict:
    also = x["also"]
    c = detail.card(x["id"])
    if x.get("part") and len(ps := passages(re.sub(r"\s+", " ", c["en"]))) > x["part"]:
        c["focus"] = locate(c["en"], ps[x["part"]])  # a long narration opens at the passage that matched
    names = []
    for j in also:
        n = store.collections()[engine.coll[j]]["name_en"]
        if n not in names:
            names.append(n)
    return {**c, "relevance": round(x["rank"], 3), "also": len(also), "also_in": names[:4]}


@app.get("/api/search")
def search(
    q: str = Query(min_length=1, max_length=4000),
    tongue: str = Query("", pattern="^(en|ar|ur|ms)?$"),  # the language the visitor chose
    coll: str = Query("", max_length=300),
    prophetic: bool = False,
    tier: int | None = Query(None, ge=1, le=6),
    offset: int = Query(0, ge=0, le=100_000),
    limit: int = Query(PAGE, ge=1, le=50),
):
    q = clean_question(q)
    if not re.search(r"\w", q):
        raise HTTPException(422, "Type a question or a few words.")
    known = set(store.collections())
    colls = tuple(sorted({c for c in coll.split(",") if c in known}))
    if tier is not None:  # more of one group
        part = [x for x in _shown(engine.search(q, tongue), colls, prophetic) if x["tier"] == tier]
        return {"tier": tier, "count": len(part), "items": [_list_item(x) for x in part[offset : offset + limit]]}
    return _first_page(q, tongue, colls, prophetic, limit)


@lru_cache(maxsize=200)
def _first_page(q: str, tongue: str, colls: tuple[str, ...], prophetic: bool, limit: int) -> dict:
    res = engine.search(q, tongue)
    items = _shown(res, colls, prophetic)
    by_tier: dict[int, list] = {}
    for x in items:
        by_tier.setdefault(x["tier"], []).append(x)
    ev = answer.evidence(engine, res.read_as, items, res.lang, res.sure, topic=res.topic) if res.confident else []
    weak = answer.closest_is_weak(items) if res.confident and not res.topic else None
    doubtful = _list_item(weak) if weak else None
    if doubtful and (at := answer.opens_at(engine, res.read_as, doubtful["en"], res.lang)):
        doubtful["focus"] = at
    quotes = []
    for e in ev:
        c = detail.card(e["id"])
        quotes.append({k: c[k] for k in ("slug", "label", "tier", "grade", "from", "from_text", "narrator", "agree", "type", "said_by", "basis")} | {k: e[k] for k in ("text", "start", "end", "before", "after")})
        quotes[-1]["ar"] = detail.told_ar(c["slug"]) if res.lang == "ar" else None  # a question in Arabic is answered in Arabic
        quotes[-1]["ur"] = c["ur"]
    return {
        "query": res.query, "lang": res.lang, "translated": res.translated, "total": len(items), "confident": res.confident, "absent": res.absent, "books": res.books,
        "only": {"id": res.only, "name": store.collections()[res.only]["name_en"], "about": res.read_as} if res.only and not colls else None, "respelt": res.respelt, "no_such": res.no_such, "closest_weak": doubtful,
        "exact": detail.card(store.db().execute("SELECT id FROM hadith WHERE slug=?", (res.exact,)).fetchone()[0]) if res.exact else None,
        "answer": quotes, "llm": llm.enabled(),
        "tiers": [
            {"tier": t, "key": store.TIERS[t][0], "name": store.TIERS[t][1], "gloss": store.TIERS[t][2], "count": len(by_tier[t]), "items": [_list_item(x) for x in by_tier[t][:limit]]}
            for t in store.SHELVES if t in by_tier
        ],
        "library": {"count": len(res.library), "more": len(res.library) >= 40, "items": [detail.library_card(x["kg"]) for x in res.library[:6]]},
        "fatwas": _fatwas(res),
    }


def _fatwas(res) -> dict:
    """In the language of the question first, and apart from them those in the other one."""
    parts = [
        {"lang": lang, "count": len(found), "bodies": len({fatwas.row(i)["body"] for i, _ in found}), "items": [fatwas.short(i) for i in fatwas.first_of_each(found)]}
        for lang, found in (res.fatwas or {"en": [], "ur": []}).items()
    ]
    return {**parts[0], "other": parts[1]}


@app.get("/api/search/library")
def search_library(q: str = Query(min_length=1, max_length=4000), tongue: str = Query("", pattern="^(en|ar|ur|ms)?$"), offset: int = Query(0, ge=0, le=100_000)):
    res = engine.search(q, tongue)
    return {"count": len(res.library), "items": [detail.library_card(x["kg"]) for x in res.library[offset : offset + 12]]}


@app.get("/api/search/fatwas")
def search_fatwas(
    q: str = Query(min_length=1, max_length=4000), tongue: str = Query("", pattern="^(en|ar|ur|ms)?$"), body: str = Query("", max_length=20), lang: str = Query("", pattern="^(en|ur)?$"), offset: int = Query(0, ge=0, le=100_000), limit: int = Query(12, ge=1, le=50)
):
    every = engine.search(q, tongue).fatwas
    found = [i for i, _ in every.get(lang or next(iter(every), ""), []) if not body or fatwas.row(i)["body"] == body]
    return {"count": len(found), "items": [fatwas.short(i) for i in found[offset : offset + limit]]}


@app.post("/api/summary")
def summary(q: str = Query(min_length=1, max_length=4000), tongue: str = Query("", pattern="^(en|ar|ur|ms)?$")):
    if not llm.enabled():
        raise HTTPException(404, "Summaries are not switched on.")
    res = engine.search(q, tongue)
    top = [x for x in res.items if x["p"] >= 0.4 and engine.has_en[x["id"]] and x["tier"] <= 4][:12]
    if not top:
        return {"ok": True, "answered": False, "points": [], "dropped": 0}
    return llm.summarise(res.translated or q, [detail.card(x["id"]) for x in top])


@app.get("/api/hadith/{slug}")
def hadith(slug: str = InPath(max_length=60)):
    h = detail.hadith(slug.lower())
    if h is None:
        raise HTTPException(404, "There is no narration with that reference.")
    return {**h, "fatwas": {**_cited_by(h["slug"], "en", 0, 5), "other": _cited_by(h["slug"], "ur", 0, 2)}}


def _cited_by(slug: str, lang: str, offset: int, limit: int) -> dict:
    found = fatwas.citing(slug)[lang] if engine.fatwas else []
    return {"lang": lang, "count": len(found), "items": [{**fatwas.short(i), "own": own} for i, own in found[offset : offset + limit]]}


@app.get("/api/hadith/{slug}/fatwas")
def cited_by(slug: str = InPath(max_length=60), lang: str = Query("en", pattern="^(en|ur)$"), offset: int = Query(0, ge=0, le=100_000), limit: int = Query(12, ge=1, le=50)):
    return _cited_by(slug.lower(), lang, offset, limit)


@app.get("/api/fatwas")
def fatwa_bodies():
    return {"bodies": fatwas.bodies() if engine.fatwas else []}


@app.get("/api/fatwa/{body}/{num}")
def fatwa(body: str = InPath(max_length=20), num: str = InPath(max_length=300)):
    i = fatwas.find(body, num) if engine.fatwas else None
    if i is None:
        raise HTTPException(404, "There is no fatwa with that number.")
    return fatwas.page(i, engine.fatwas.like(i))


@app.get("/api/routes/{record}")
def routes(record: int = InPath(ge=0, le=MOST), scope: str = Query("six", pattern="^(six|nine|all)$"), companion: int | None = Query(None, ge=0, le=MOST)):
    return detail.routes(record, scope, companion)


@app.get("/api/narrator/{i}")
def narrator(i: int = InPath(ge=0, le=MOST)):
    n = detail.narrator(i)
    if n is None:
        raise HTTPException(404, "There is no narrator with that number.")
    return n


@app.get("/api/library/{i}")
def library(i: int = InPath(ge=0, le=MOST)):
    h = detail.library_hadith(i)
    if h is None:
        raise HTTPException(404, "There is no library record with that number.")
    return h


@app.get("/api/collections")
def collections():
    out = []
    for c in store.collections().values():
        t = {str(r[0]): r[1] for r in store.db().execute("SELECT tier, count(*) FROM hadith WHERE coll=? GROUP BY 1", (c["id"],))}
        out.append({**{k: c[k] for k in ("id", "name_en", "name_ar", "author_en", "died_ah", "kind", "n", "n_en")}, "tiers": t})
    return {"collections": out, "stats": store.stats()}


@app.get("/api/collections/{cid}")
def collection(cid: str):
    c = store.collections().get(cid)
    if c is None:
        raise HTTPException(404, "There is no collection with that name.")
    books = [{"no": r["book_no"], "en": store.clean_heading(r["name_en"]), "ar": r["name_ar"], "n": r["n"]}
             for r in store.db().execute("SELECT * FROM books WHERE coll=? ORDER BY first_id", (cid,))]
    return {**{k: c[k] for k in ("id", "name_en", "name_ar", "author_en", "author_ar", "died_ah", "kind", "n", "n_en")}, "books": books}


@app.get("/api/collections/{cid}/{book}")
def book(cid: str, book: int = InPath(ge=0, le=MOST), offset: int = Query(0, ge=0, le=MOST), limit: int = Query(20, ge=1, le=50)):
    ids = [r[0] for r in store.db().execute("SELECT id FROM hadith WHERE coll=? AND book_no=? ORDER BY id LIMIT ? OFFSET ?", (cid, book, limit, offset))]
    n = store.db().execute("SELECT n FROM books WHERE coll=? AND book_no=?", (cid, book)).fetchone()
    if n is None:
        raise HTTPException(404, "There is no book with that number in this collection.")
    en, ar = store.book_names()[(cid, book)]
    return {"coll": cid, "coll_name": store.collections()[cid]["name_en"], "book": book, "en": en, "ar": ar, "count": n[0], "items": [detail.card(i) for i in ids]}


@app.get("/api/stats")
def stats():
    return store.stats()


@app.get("/{path:path}", include_in_schema=False)
def site(path: str):
    if path.startswith("api/"):
        return JSONResponse({"detail": "Not found"}, 404)
    if "\0" in path:
        return JSONResponse({"detail": "Not found"}, 404)
    f = (DIST / path).resolve()
    if path and f.is_file() and DIST.resolve() in f.parents:
        return FileResponse(f)
    if path.startswith("assets/"):  # a page of an older build asks for a file that is gone
        return JSONResponse({"detail": "Not found"}, 404, headers={"Cache-Control": "no-store"})
    index: Path = DIST / "index.html"
    if not index.exists():
        return JSONResponse({"detail": "The site has not been built. Run: npm --prefix web run build"}, 503)
    return FileResponse(index, headers={"Cache-Control": "no-cache"})
