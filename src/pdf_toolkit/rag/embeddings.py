"""Embedder interface and the built-in local embedder.

``HashingEmbedder`` needs no model, no download and no network: it maps words to a
fixed-size vector with a stable hash (the "hashing trick"). It captures *word overlap*
only, not meaning, so "car" will not match "automobile". Plug in a real embedding model
by implementing :class:`Embedder` (see docs/rag-guide.md).
"""
from __future__ import annotations

import hashlib
import math
import re
from typing import Any, Protocol, Sequence, runtime_checkable

from ..exceptions import RAGError

STOPWORDS = frozenset(
    "a an and are as at be but by for from has have if in into is it its of on or that the "
    "their then there these this to was were what when where which who why will with how do "
    "does did can could should would about than also not no".split())

_TOKEN = re.compile(r"[^\W_]+", re.UNICODE)


def tokenize(text: str, drop_stopwords: bool = True) -> list[str]:
    """Lower-case word tokens; stop words are dropped unless that would leave nothing."""
    toks = [t for t in _TOKEN.findall(text.lower())]
    if drop_stopwords:
        kept = [t for t in toks if t not in STOPWORDS]
        return kept or toks
    return toks


@runtime_checkable
class Embedder(Protocol):
    """Turns texts into equal-length vectors. Vectors should be L2-normalised."""

    name: str
    dimension: int

    def embed(self, texts: Sequence[str]) -> list[list[float]]:
        """Return one vector per input text, in order."""
        ...

    def spec(self) -> dict[str, Any]:
        """JSON-serialisable description stored in the index to detect mismatches."""
        ...


class HashingEmbedder:
    """Deterministic, local, dependency-free bag-of-words embedder (unigrams + bigrams)."""

    name = "hashing-v1"

    def __init__(self, dimension: int = 1024) -> None:
        if not isinstance(dimension, int) or dimension < 64:
            raise RAGError(f"dimension must be an integer of at least 64 (got {dimension!r}).")
        self.dimension = dimension

    def spec(self) -> dict[str, Any]:
        return {"type": "hashing", "name": self.name, "dimension": self.dimension}

    def _slot(self, feature: str) -> tuple[int, float]:
        digest = hashlib.blake2b(feature.encode("utf-8"), digest_size=8).digest()
        value = int.from_bytes(digest, "big")
        return value % self.dimension, 1.0 if (value >> 63) & 1 else -1.0

    def embed(self, texts: Sequence[str]) -> list[list[float]]:
        out: list[list[float]] = []
        for text in texts:
            vec = [0.0] * self.dimension
            toks = tokenize(text)
            counts: dict[str, int] = {}
            for t in toks:
                counts[t] = counts.get(t, 0) + 1
            for a, b in zip(toks, toks[1:]):
                counts[f"{a} {b}"] = counts.get(f"{a} {b}", 0) + 1
            for feature, c in counts.items():
                idx, sign = self._slot(feature)
                weight = 1.0 + math.log(c)
                if " " in feature:
                    weight *= 0.5       # bigrams count for less than single words
                vec[idx] += sign * weight
            norm = math.sqrt(sum(v * v for v in vec))
            out.append([v / norm for v in vec] if norm else vec)
        return out


def embedder_from_spec(spec: dict[str, Any]) -> Embedder:
    """Recreate a built-in embedder from an index manifest."""
    if spec.get("type") == "hashing":
        return HashingEmbedder(int(spec.get("dimension", 1024)))
    raise RAGError(
        f"This index was built with embedder {spec!r}, which the command line cannot "
        "recreate. Use the Python API and pass the same embedder to RAGIndex.load().")
