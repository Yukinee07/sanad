"""Reads a question and its passages on a graphics card: the same two models as in rerank.py,
at full precision, through PyTorch. Used where HADITH_CARD=on is set, such as on a Hugging
Face Space, which lends a card for the length of each call (deploy/README.md)."""

from __future__ import annotations

import json
import re
from pathlib import Path

import numpy as np
import torch
from huggingface_hub import hf_hub_download
from safetensors.torch import load_file
from torch import nn
from torch.nn import functional as F

from app.rerank import SOURCES

try:
    from spaces import GPU
except ImportError:  # a computer with a card of its own

    def GPU(**_):
        return lambda f: f


# The names the weights have in their files, and those they have here
NAMES = {"attention.self.query": "q", "attention.self.key": "k", "attention.self.value": "v", "attention.output.dense": "o", "attention.output.LayerNorm": "a",
         "intermediate.dense": "up", "output.dense": "down", "output.LayerNorm": "b", "embeddings.word_embeddings": "word", "embeddings.position_embeddings": "place",
         "embeddings.token_type_embeddings": "kind", "embeddings.LayerNorm": "norm", "pooler.dense": "pool", "classifier.dense": "pool", "classifier.out_proj": "head", "classifier": "head"}


class Layer(nn.Module):
    def __init__(self, d: int, inner: int, heads: int, eps: float):
        super().__init__()
        self.heads = heads
        self.q, self.k, self.v, self.o, self.up, self.down = (nn.Linear(a, b) for a, b in [(d, d)] * 4 + [(d, inner), (inner, d)])
        self.a, self.b = nn.LayerNorm(d, eps), nn.LayerNorm(d, eps)

    def forward(self, x: torch.Tensor, mask: torch.Tensor) -> torch.Tensor:
        n, length, d = x.shape
        q, k, v = (f(x).view(n, length, self.heads, -1).transpose(1, 2) for f in (self.q, self.k, self.v))
        x = self.a(x + self.o(F.scaled_dot_product_attention(q, k, v, attn_mask=mask).transpose(1, 2).reshape(n, length, d)))
        return self.b(x + self.down(F.gelu(self.up(x))))


class Net(nn.Module):
    """A BERT or an XLM-RoBERTa that gives one score for a question with a passage."""

    def __init__(self, repo: str):
        super().__init__()
        c = json.loads(Path(hf_hub_download(repo, "config.json")).read_text(encoding="utf-8"))
        d, eps = c["hidden_size"], c["layer_norm_eps"]
        self.first = c["pad_token_id"] + 1 if c["model_type"] == "xlm-roberta" else 0  # where counting the places begins
        self.word, self.place, self.kind = nn.Embedding(c["vocab_size"], d), nn.Embedding(c["max_position_embeddings"], d), nn.Embedding(c["type_vocab_size"], d)
        self.norm, self.pool, self.head = nn.LayerNorm(d, eps), nn.Linear(d, d), nn.Linear(d, 1)
        self.layers = nn.ModuleList(Layer(d, c["intermediate_size"], c["num_attention_heads"], eps) for _ in range(c["num_hidden_layers"]))
        own = {}
        for k, w in load_file(hf_hub_download(repo, "model.safetensors")).items():
            layer, name, end = re.fullmatch(r"(?:bert\.|roberta\.)?(?:encoder\.layer\.(\d+)\.)?(.+)\.(\w+)", k).groups()
            if name in NAMES:
                own[f"layers.{layer}." * bool(layer) + f"{NAMES[name]}.{end}"] = w.float()
        self.load_state_dict(own)  # complains if one is missing or too many

    def forward(self, ids: torch.Tensor, mask: torch.Tensor, types: torch.Tensor) -> torch.Tensor:
        places = torch.arange(ids.shape[1], device=ids.device) + self.first
        x = self.norm(self.word(ids) + self.place(places) + self.kind(types if self.kind.num_embeddings > 1 else torch.zeros_like(types)))
        for layer in self.layers:
            x = layer(x, mask[:, None, None, :].bool())
        return self.head(torch.tanh(self.pool(x[:, 0]))).reshape(-1)


NETS = {name: Net(repo).to("cuda").eval() for name, (repo, _) in SOURCES.items()}


@GPU(duration=4)
def read(name: str, feeds: list[tuple[np.ndarray, np.ndarray, np.ndarray]]) -> list[np.ndarray]:
    with torch.inference_mode():
        return [NETS[name](*(torch.from_numpy(a).to("cuda") for a in feed)).cpu().numpy() for feed in feeds]
