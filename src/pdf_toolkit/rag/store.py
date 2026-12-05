"""A small local vector store: JSON metadata + a NumPy matrix, exact cosine search.

Files in the index folder: ``manifest.json`` (settings, embedder, sources), ``chunks.json``
(text + source + page for every chunk) and ``vectors.npy`` (one row per chunk). Nothing is
pickled. The folder contains document text, so keep it out of source control.
Exact brute-force search is fine up to roughly tens of thousands of chunks.
"""
from __future__ import annotations

import json
import shutil
from pathlib import Path
from typing import Any, Sequence

from .._common import PathLike
from ..exceptions import RAGDependencyError, RAGIndexError
from .models import Chunk, RetrievedChunk

FORMAT_VERSION = 1


def _numpy():
    try:
        import numpy as np
    except ImportError as exc:  # pragma: no cover - depends on environment
        raise RAGDependencyError(
            "The RAG module needs NumPy. Install it with: pip install -r requirements-rag.txt") from exc
    return np


class VectorStore:
    """In-memory chunks + vectors with save/load and cosine top-k search."""

    def __init__(self, embedder_spec: dict[str, Any], settings: dict[str, Any] | None = None) -> None:
        self.embedder_spec = embedder_spec
        self.settings = dict(settings or {})
        self.chunks: list[Chunk] = []
        self._vectors = None  # numpy array (n, d) or None when empty

    def __len__(self) -> int:
        return len(self.chunks)

    @property
    def sources(self) -> dict[str, str]:
        """``{file name: sha256}`` of every indexed PDF."""
        return {c.source: c.source_sha256 for c in self.chunks}

    def add(self, chunks: Sequence[Chunk], vectors: Sequence[Sequence[float]]) -> None:
        np = _numpy()
        if len(chunks) != len(vectors):
            raise RAGIndexError(f"Got {len(chunks)} chunks but {len(vectors)} vectors.")
        if not chunks:
            return
        arr = np.asarray(vectors, dtype=np.float32)
        if arr.ndim != 2:
            raise RAGIndexError("Embedder returned vectors of inconsistent length.")
        if self._vectors is not None and arr.shape[1] != self._vectors.shape[1]:
            raise RAGIndexError(f"Vector size {arr.shape[1]} does not match the index "
                                f"({self._vectors.shape[1]}); use the same embedder as at indexing time.")
        self.chunks.extend(chunks)
        self._vectors = arr if self._vectors is None else np.vstack([self._vectors, arr])

    def search(self, query_vector: Sequence[float], top_k: int = 5) -> list[RetrievedChunk]:
        """Return up to ``top_k`` chunks by cosine similarity, best first."""
        np = _numpy()
        if top_k < 1:
            raise RAGIndexError("top_k must be at least 1.")
        if self._vectors is None or not len(self.chunks):
            return []
        q = np.asarray(query_vector, dtype=np.float32)
        if q.shape != (self._vectors.shape[1],):
            raise RAGIndexError(f"Query vector has size {q.shape} but the index uses "
                                f"{self._vectors.shape[1]}; embedder mismatch.")
        qn = float(np.linalg.norm(q))
        if qn == 0.0:
            return []
        norms = np.linalg.norm(self._vectors, axis=1)
        norms[norms == 0.0] = 1.0
        scores = (self._vectors @ q) / (norms * qn)
        order = np.argsort(-scores, kind="stable")[:top_k]
        return [RetrievedChunk(self.chunks[i], float(scores[i])) for i in order]

    # ------------------------------------------------------------------ persistence
    def save(self, directory: PathLike, overwrite: bool = False) -> Path:
        """Write the index. Refuses to touch an existing folder unless ``overwrite``."""
        np = _numpy()
        d = Path(directory)
        if d.exists() and not d.is_dir():
            raise RAGIndexError(f"{d} exists and is not a folder.")
        if d.exists() and any(d.iterdir()):
            if not overwrite:
                raise RAGIndexError(f"Index folder {d} already exists and is not empty. "
                                    "Choose a new folder, or opt in to replacing it.")
            if not (d / "manifest.json").is_file():
                raise RAGIndexError(f"{d} is not a RAG index folder (no manifest.json); "
                                    "refusing to overwrite it.")
        d.mkdir(parents=True, exist_ok=True)
        manifest = {"format": FORMAT_VERSION, "embedder": self.embedder_spec,
                    "settings": self.settings, "chunk_count": len(self.chunks),
                    "sources": self.sources}
        vec = self._vectors if self._vectors is not None else np.zeros((0, 0), dtype=np.float32)
        # write all three files; manifest last so a half-written index is not mistaken for a good one
        (d / "chunks.json").write_text(
            json.dumps([c.to_dict() for c in self.chunks], ensure_ascii=False), encoding="utf-8")
        np.save(d / "vectors.npy", vec, allow_pickle=False)
        (d / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
        return d

    @classmethod
    def load(cls, directory: PathLike) -> "VectorStore":
        np = _numpy()
        d = Path(directory)
        man = d / "manifest.json"
        if not d.is_dir() or not man.is_file():
            raise RAGIndexError(f"No RAG index found at {d}. Build one with 'pdf-toolkit rag index'.")
        try:
            manifest = json.loads(man.read_text(encoding="utf-8"))
            chunks = [Chunk.from_dict(c) for c in json.loads((d / "chunks.json").read_text(encoding="utf-8"))]
            vectors = np.load(d / "vectors.npy", allow_pickle=False)
        except (OSError, ValueError, TypeError, KeyError) as exc:
            raise RAGIndexError(f"The index at {d} is damaged or incomplete: {exc}") from exc
        if manifest.get("format") != FORMAT_VERSION:
            raise RAGIndexError(f"Unsupported index format {manifest.get('format')!r} at {d}.")
        if len(chunks) != len(vectors) or len(chunks) != manifest.get("chunk_count"):
            raise RAGIndexError(f"The index at {d} is inconsistent (chunk and vector counts differ).")
        store = cls(manifest["embedder"], manifest.get("settings"))
        store.chunks = chunks
        store._vectors = vectors if len(chunks) else None
        return store

    @staticmethod
    def remove(directory: PathLike) -> None:
        """Delete an index folder (only if it holds a manifest.json)."""
        d = Path(directory)
        if (d / "manifest.json").is_file():
            shutil.rmtree(d)
