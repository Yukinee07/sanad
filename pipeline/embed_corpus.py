"""Embed the corpus.

Every vector is kept with a fingerprint of the very text it was made from. After a
change to the collections only new or changed passages are computed, and a vector
can never be handed to another narration. Finished blocks are kept, so a run that
is interrupted goes on where it stopped.

  meanings  every meaning group of the Arabic library, with BGE-M3, so a question
            in any language can reach narrations that have no translation
  english   every English narration with its book and chapter heading, with Arctic
  english_m the same text with BGE-M3, for questions in other languages
  explained the explanations of HadeethEnc.com, with Arctic: they say in today's
            words what an old translation says in its own
  cited     what the fatwas quote, with Arctic, to find which narration it is
  fatwa     the title and the question of every fatwa in English, with Arctic
  titles    the title alone, which says in a line what a long question comes to
  urdu      the Urdu translations, with BGE-M3, for questions in Urdu
  fatwa_m   the title of every fatwa with BGE-M3, for the ones in Urdu and for
            questions in other languages
"""

from __future__ import annotations

import ctypes
import hashlib
import re
import sqlite3
import sys
import time
from pathlib import Path

import numpy as np

from app.embed import Embedder
from app.text import ar_bare, passages

ROOT = Path(__file__).resolve().parent.parent
BUILD = ROOT / "data" / "build"
KG = ROOT / "data" / "raw" / "hadith-kg" / "hadith-kg.db"
BLOCK = 500


def polite() -> None:
    try:  # below-normal priority: the machine stays responsive for its owner
        ctypes.windll.kernel32.SetPriorityClass(ctypes.windll.kernel32.GetCurrentProcess(), 0x4000)
    except AttributeError:
        pass


def english(path: Path = BUILD / "core.db"):
    c = sqlite3.connect(f"file:{path.as_posix()}?mode=ro", uri=True)
    q = """SELECT h.id, h.narrator, h.text_en, h.chapter_en, b.name_en FROM hadith h LEFT JOIN books b ON b.coll=h.coll AND b.book_no=h.book_no
           WHERE h.text_en <> '' AND h.source_id IS NULL ORDER BY h.id"""
    for i, nar, en, chap, book in c.execute(q):
        head = " - ".join(x for x in (re.sub(r"\s*\(Kitab[^)]*\)", "", book or ""), chap or "") if x)
        for p in passages(re.sub(r"\s+", " ", en)):
            yield i, f"{head}\n{p}" if head else p


def meanings():
    c = sqlite3.connect(f"file:{KG.as_posix()}?mode=ro", uri=True)
    for i, t in c.execute("SELECT id, nass FROM meaning_groups WHERE length(nass) > 3 ORDER BY id"):
        yield i, " ".join(ar_bare(t).split()[:160])


def explained(path: Path = BUILD / "search.db"):
    c = sqlite3.connect(f"file:{path.as_posix()}?mode=ro", uri=True)
    for i, title, text in c.execute("SELECT id, title_en, explanation_en FROM explain WHERE explanation_en IS NOT NULL ORDER BY id"):
        for p in passages(re.sub(r"\s+", " ", text)):
            yield i, f"{title}\n{p}"


def cited(path: Path = BUILD / "fatwa.db"):
    c = sqlite3.connect(f"file:{path.as_posix()}?mode=ro", uri=True)
    yield from c.execute("SELECT id, words FROM quote WHERE ar=0 ORDER BY id")


def fatwa(path: Path = BUILD / "fatwa.db", most: int = 90):
    """A question is found by what was asked, not by what was answered."""
    c = sqlite3.connect(f"file:{path.as_posix()}?mode=ro", uri=True)
    for i, title, question in c.execute("SELECT id, title, question FROM fatwa WHERE lang='en' ORDER BY id"):
        q = " ".join(question.split()[:most])
        yield i, title if q.strip(" ?.") == title.strip(" ?.") else f"{title}\n{q}"


def titles():
    """A title of a word or two ("Smoking") is helped by how the question begins."""
    for i, text in fatwa(most=25):
        title, _, question = text.partition("\n")
        yield i, title if len(title.split()) > 3 else f"{title}. {question}"


def titles_m(path: Path = BUILD / "fatwa.db"):
    """The same for all of them. Deoband's titles are often cut short, so there the question helps."""
    yield from titles()
    c = sqlite3.connect(f"file:{path.as_posix()}?mode=ro", uri=True)
    for i, title, question in c.execute("SELECT id, title, question FROM fatwa WHERE lang<>'en' ORDER BY id"):
        q = " ".join(question.split()[:32])
        yield i, q if q.startswith(title.removesuffix(" …")) else f"{title}\n{q}".strip()


def urdu(path: Path = BUILD / "urdu.db"):
    c = sqlite3.connect(f"file:{path.as_posix()}?mode=ro", uri=True)
    for i, t in c.execute("SELECT hadith_id, search FROM urdu ORDER BY hadith_id"):
        for p in passages(t):
            yield i, p


JOBS = {"explained": (explained, "arctic-m-v2", 384), "meanings": (meanings, "bge-m3", 256), "english": (english, "arctic-m-v2", 384), "english_m": (english, "bge-m3", 256),
        "cited": (cited, "arctic-m-v2", 192), "fatwa": (fatwa, "arctic-m-v2", 160), "titles": (titles, "arctic-m-v2", 96), "fatwa_m": (titles_m, "bge-m3", 96), "urdu": (urdu, "bge-m3", 256)}


def prints(job: str, texts: list[str]) -> np.ndarray:
    """A fingerprint for each text, together with the model that reads it."""
    _, model, max_len = JOBS[job]
    head = f"{model}|{max_len}|"
    return np.array([int.from_bytes(hashlib.blake2b((head + t).encode(), digest_size=8).digest(), "little") for t in texts], dtype=np.uint64)


def run(job: str, threads: int) -> None:
    source, model, max_len = JOBS[job]
    items, t0 = list(source()), time.time()
    keys = prints(job, [t for _, t in items])
    known: dict[int, np.ndarray] = {}
    vec_file, key_file = BUILD / f"vec_{job}.npy", BUILD / f"vec_{job}_keys.npy"
    if vec_file.exists() and key_file.exists():
        old, old_keys = np.load(vec_file), np.load(key_file)
        assert len(old) == len(old_keys), f"{vec_file.name} and {key_file.name} are out of step: delete both"
        known = dict(zip(old_keys.tolist(), old))
    todo = [i for i in {k: i for i, k in enumerate(keys.tolist()) if k not in known}.values()]
    parts = BUILD / "parts"
    parts.mkdir(exist_ok=True)
    emb, used = None, []
    blocks = [todo[a : a + BLOCK] for a in range(0, len(todo), BLOCK)]
    for n, block in enumerate(blocks):
        f = parts / f"{job}_{hashlib.blake2b(keys[block].tobytes(), digest_size=8).hexdigest()}.npy"
        used.append(f)
        if not f.exists():
            emb = emb or Embedder(model, threads=threads, max_len=max_len)
            np.save(f, emb.docs([items[i][1] for i in block]).astype(np.float16))
            print(f"{job} {n+1}/{len(blocks)} about {(time.time()-t0)/(n+1)*(len(blocks)-n-1)/60:.0f} min left", flush=True)
        known.update(zip(keys[block].tolist(), np.load(f)))
    vec = np.stack([known[k] for k in keys.tolist()])
    np.save(vec_file, vec)
    np.save(key_file, keys)
    np.save(BUILD / f"vec_{job}_ids.npy", np.array([i for i, _ in items], dtype=np.int64))
    for f in used:
        f.unlink()
    print(f"{job} DONE {vec.shape}, {len(todo)} new, in {(time.time()-t0)/60:.1f} min", flush=True)


if __name__ == "__main__":
    polite()
    n = int(sys.argv[1]) if len(sys.argv) > 1 else 10
    for job in sys.argv[2:] or list(JOBS):
        run(job, n)
