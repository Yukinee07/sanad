"""Questions people often ask, each with the narrations that speak to it.

Everyday words are often far from the words of the narration ("paying money under
the table" is bribery), but close to another way of asking the same thing. So a new
question is also compared, by meaning, with the questions in asked.txt. Each of them
was written by hand and read against the narrations it names; a test keeps checking
that those exist and hold one of the words given at the end of the line.

    question ; the same in other words | narrations | words, one of which they must contain

"none" stands for a question that no narration speaks to directly.

As with known.py this only decides what is found first. It says nothing about how
sound a narration is, and nothing from the list is ever shown to a visitor.
"""

from __future__ import annotations

import hashlib
from collections.abc import Callable
from pathlib import Path

import numpy as np

FILE = Path(__file__).with_name("asked.txt")
CACHE = Path(__file__).resolve().parent.parent / "data" / "build"


def lines() -> list[tuple[list[str], list[str], list[str]]]:
    out = []
    for line in FILE.read_text(encoding="utf-8").splitlines():
        if line.strip() and not line.startswith("#"):
            questions, slugs, words = (x.strip() for x in line.split("|"))
            out.append(([q.strip() for q in questions.split(";")], [] if slugs == "none" else slugs.split(), words.split("/")))
    return out


class Asked:
    """The list as vectors. They are kept on disk until the list or its wording changes."""

    def __init__(self, english, multilingual, gloss: Callable[[str], str]):
        listed = lines()
        self.slugs = [s for _, s, _ in listed]
        self.texts = [q for qs, _, _ in listed for q in qs]
        self.owner = np.array([k for k, (qs, _, _) in enumerate(listed) for _ in qs])
        self.vec = {"en": self._vectors("en", english, [gloss(q) for q in self.texts]), "other": self._vectors("other", multilingual, self.texts)}

    @staticmethod
    def _vectors(name: str, embedder, texts: list[str]) -> np.ndarray:
        key = hashlib.sha1("\n".join([embedder.name, *texts]).encode()).hexdigest()[:16]
        f = CACHE / f"asked_{name}_{key}.npy"
        if f.exists():
            return np.load(f)
        for old in CACHE.glob(f"asked_{name}_*.npy"):
            old.unlink()
        v = embedder.queries(texts).astype(np.float32)
        np.save(f, v)
        return v

    def nearest(self, name: str, ask: np.ndarray, k: int = 2) -> list[tuple[float, list[str], str]]:
        """The k closest entries: how close, the narrations they name, and the question as
        listed. None at all when the closest one is a question that has no narration."""
        close = self.vec[name] @ ask
        out, seen = [], set()
        for j in np.argsort(-close, kind="stable")[: 6 * k]:
            if (line := int(self.owner[j])) not in seen and len(out) < k:
                seen.add(line)
                out.append((float(close[j]), self.slugs[line], self.texts[j]))
        return out if out[0][1] else []
