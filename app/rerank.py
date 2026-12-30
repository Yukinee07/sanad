"""A small cross-encoder that reads question and passage together."""

from __future__ import annotations

import os
from pathlib import Path

import numpy as np
from tokenizers import Tokenizer, Truncation

from app.embed import MODELS, fetch_model, session


SOURCES = {
    "minilm-l6": ("cross-encoder/ms-marco-MiniLM-L6-v2", "onnx/model_quint8_avx2.onnx"),  # English
    "mminilm-l12": ("cross-encoder/mmarco-mMiniLMv2-L12-H384-v1", "onnx/model_quint8_avx2.onnx"),  # many languages
}


CARD = os.environ.get("HADITH_CARD", "").lower() in ("on", "1", "true", "yes")  # read on a graphics card, see card.py


class Reranker:
    def __init__(self, name: str = "minilm-l6", threads: int = 6, max_len: int = 256):
        self.name = name
        d: Path = MODELS / name
        fetch_model(d, *SOURCES[name])
        self.sess = session(d / "model.onnx", threads)
        self.tok = Tokenizer.from_file(str(d / "tokenizer.json")).compile()
        self.trunc = Truncation(max_len, "only_second")
        self.most_asked = max_len // 2
        self.inputs = {i.name for i in self.sess.get_inputs()}
        self.pad = 1 if name == "mminilm-l12" else 0

    def score(self, query: str, passages: list[str], tokens_per_batch: int = 6000) -> np.ndarray:
        # Room must be left for the passage, whatever was typed: long quotations, emoji, vowel signs.
        while (n := len(self.tok.encode(query, padding=None, truncation=None).ids)) > self.most_asked:
            query = query[: max(1, len(query) * self.most_asked // n)]
        encs = self.tok.encode_batch([(query, p) for p in passages], padding=None, truncation=self.trunc)
        order = sorted(range(len(encs)), key=lambda i: len(encs[i].ids))
        batches: list[list[int]] = []
        feeds: list[tuple[np.ndarray, np.ndarray, np.ndarray]] = []
        batch: list[int] = []
        for k, i in enumerate(order):
            batch.append(i)
            nxt = len(encs[order[k + 1]].ids) if k + 1 < len(order) else 0
            if k + 1 == len(order) or (len(batch) + 1) * nxt > tokens_per_batch:
                n = max(len(encs[j].ids) for j in batch)
                ids, mask, typ = (np.zeros((len(batch), n), dtype=np.int64) for _ in range(3))
                ids += self.pad
                for r, j in enumerate(batch):
                    m = len(encs[j].ids)
                    ids[r, :m], mask[r, :m], typ[r, :m] = encs[j].ids, 1, encs[j].type_ids
                batches.append(batch)
                feeds.append((ids, mask, typ))
                batch = []
        out = np.zeros(len(passages), dtype=np.float32)
        for own, scores in zip(batches, self._read(feeds)):
            out[own] = scores
        return out

    def _read(self, feeds: list[tuple[np.ndarray, np.ndarray, np.ndarray]]) -> list[np.ndarray]:
        if CARD and feeds:
            from app import card

            try:
                return card.read(self.name, feeds)
            except Exception as e:  # none is free, or the visitor has used up the day's share
                print(f"read on the processor instead: {type(e).__name__}: {str(e)[:200]}", flush=True)
        names = ("input_ids", "attention_mask", "token_type_ids")
        return [self.sess.run(None, {k: v for k, v in zip(names, f) if k in self.inputs})[0].reshape(-1) for f in feeds]
