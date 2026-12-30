"""Text embedding on the CPU with ONNX Runtime. The same code embeds the corpus
at build time and the question at query time."""

from __future__ import annotations

import os
from pathlib import Path

import numpy as np
import onnxruntime as ort
from tokenizers import Tokenizer

MODELS = Path(__file__).resolve().parent.parent / "data" / "models"
SPECS = {
    # name: (repo, onnx file, pooling, query prefix, document prefix)
    "arctic-m-v2": ("Snowflake/snowflake-arctic-embed-m-v2.0", "onnx/model_int8.onnx", "cls", "query: ", ""),
    "gte-mb": ("onnx-community/gte-multilingual-base", "onnx/model_int8.onnx", "cls", "", ""),
    "e5-base": ("Xenova/multilingual-e5-base", "onnx/model_int8.onnx", "mean", "query: ", "passage: "),
    "bge-m3": ("Xenova/bge-m3", "onnx/model_int8.onnx", "cls", "", ""),
}


def fetch(name: str) -> Path:
    repo, onnx, *_ = SPECS[name]
    d = MODELS / name
    if not (d / onnx).exists() or not (d / "tokenizer.json").exists():
        from huggingface_hub import hf_hub_download

        for f in (onnx, "tokenizer.json"):
            hf_hub_download(repo, f, local_dir=d)
    return d


def fetch_model(d: Path, repo: str, onnx: str) -> None:
    """A model kept as <name>/model.onnx, downloaded the first time it is needed."""
    if (d / "model.onnx").exists() and (d / "tokenizer.json").exists():
        return
    import shutil

    from huggingface_hub import hf_hub_download

    d.mkdir(parents=True, exist_ok=True)
    for f, to in ((onnx, "model.onnx"), ("tokenizer.json", "tokenizer.json")):
        shutil.copyfile(hf_hub_download(repo, f), d / to)


def session(path: Path, threads: int) -> ort.InferenceSession:
    o = ort.SessionOptions()
    o.intra_op_num_threads = threads
    o.inter_op_num_threads = 1
    o.graph_optimization_level = ort.GraphOptimizationLevel.ORT_ENABLE_ALL
    o.add_session_config_entry("session.intra_op.allow_spinning", "0")  # idle threads must not burn CPU
    return ort.InferenceSession(str(path), o, providers=["CPUExecutionProvider"])


class Embedder:
    def __init__(self, name: str, threads: int | None = None, max_len: int = 384):
        _, onnx, self.pool, self.qp, self.dp = SPECS[name]
        d = fetch(name)
        self.name = name
        self.sess = session(d / onnx, threads or min(8, max(2, (os.cpu_count() or 4) // 2)))
        self.tok = Tokenizer.from_file(str(d / "tokenizer.json")).compile()
        self.max_len = max_len
        self.inputs = {i.name for i in self.sess.get_inputs()}
        self.out = [o.name for o in self.sess.get_outputs()]

    def _cut(self, ids: list[int]) -> list[int]:
        ids = list(ids)
        return ids if len(ids) <= self.max_len else ids[: self.max_len - 1] + ids[-1:]  # keep the end marker

    def _run(self, encs: list[list[int]]) -> np.ndarray:
        n = max(len(e) for e in encs)
        ids = np.ones((len(encs), n), dtype=np.int64)  # <pad> is 1 for all of these models
        mask = np.zeros_like(ids)
        for i, e in enumerate(encs):
            ids[i, : len(e)] = e
            mask[i, : len(e)] = 1
        feed = {"input_ids": ids, "attention_mask": mask}
        if "token_type_ids" in self.inputs:
            feed["token_type_ids"] = np.zeros_like(ids)
        res = self.sess.run([self.out[0]], feed)[0]
        if res.ndim == 3:
            if self.pool == "cls":
                res = res[:, 0]
            else:
                m = mask[..., None].astype(np.float32)
                res = (res * m).sum(1) / m.sum(1)
        return res / np.linalg.norm(res, axis=1, keepdims=True)

    def encode(self, texts: list[str], prefix: str = "", tokens_per_batch: int = 4096) -> np.ndarray:
        encs = [self._cut(e.ids) for e in self.tok.encode_batch([prefix + t for t in texts], padding=None, truncation=None)]
        order = sorted(range(len(encs)), key=lambda i: len(encs[i]))
        out, batch = None, []
        for k, i in enumerate(order):
            batch.append(i)
            nxt = len(encs[order[k + 1]]) if k + 1 < len(order) else 0
            if k + 1 == len(order) or (len(batch) + 1) * nxt > tokens_per_batch:
                v = self._run([encs[j] for j in batch])
                if out is None:
                    out = np.zeros((len(texts), v.shape[1]), dtype=np.float32)
                out[batch] = v
                batch = []
        return out

    def queries(self, texts: list[str]) -> np.ndarray:
        return self.encode(texts, self.qp)

    def docs(self, texts: list[str]) -> np.ndarray:
        return self.encode(texts, self.dp)
