"""Persistent vector stores for the RAG index.

An index is a folder holding ``manifest.json`` (format, backend, embedding model, chunking
settings, indexed files) plus the vectors and chunk text, stored by one of two backends:

* ``chroma`` (default): a local `Chroma <https://www.trychroma.com>`_ database in the
  ``chroma/`` sub-folder (HNSW approximate nearest-neighbour search, cosine similarity,
  telemetry switched off, no embedding model of its own: we always hand it the vectors).
* ``numpy``: ``vectors.npy`` + ``chunks.json`` with exact brute-force cosine search. No extra
  package beyond NumPy; fine for small collections (up to tens of thousands of chunks).

Every chunk keeps ``source`` (file name), ``page``, position and the file SHA-256 next to its
vector. The folder contains document text, so keep it out of source control.
"""
from __future__ import annotations

import json
import os
import shutil
from abc import ABC, abstractmethod
from pathlib import Path
from typing import Any, Sequence

from .._common import PathLike
from ..exceptions import RAGDependencyError, RAGIndexError
from .models import Chunk, RetrievedChunk

FORMAT_VERSION = 2
BACKENDS = ("chroma", "numpy")
DEFAULT_BACKEND = "chroma"
COLLECTION = "chunks"
_CHROMA_BATCH = 256


def _numpy():
    try:
        import numpy as np
    except ImportError as exc:  # pragma: no cover - depends on environment
        raise RAGDependencyError(
            "The RAG module needs NumPy. Install it with: pip install -r requirements-rag.txt") from exc
    return np


def _chromadb():
    os.environ.setdefault("ANONYMIZED_TELEMETRY", "False")   # belt and braces; Settings sets it too
    try:
        import chromadb
    except ImportError as exc:
        raise RAGDependencyError(
            "The default vector database needs ChromaDB. Install it with: "
            "pip install -r requirements-rag.txt   (or use '--store numpy' for the small built-in store)."
        ) from exc
    return chromadb


def _clear_chroma_cache() -> None:
    """Forget Chroma's per-process client cache (needed after deleting an index folder)."""
    try:
        from chromadb.api.shared_system_client import SharedSystemClient
        SharedSystemClient.clear_system_cache()
    except Exception:  # pragma: no cover - internal API may move between versions
        pass


class VectorStore(ABC):
    """A folder-backed collection of chunks and their vectors with cosine top-k search."""

    backend = ""

    def __init__(self, directory: Path, embedder_spec: dict[str, Any], settings: dict[str, Any] | None = None,
                 sources: dict[str, str] | None = None, count: int = 0, dimension: int | None = None) -> None:
        self.directory = directory
        self.embedder_spec = embedder_spec
        self.settings = dict(settings or {})
        self._sources = dict(sources or {})
        self._count = count
        self.dimension = dimension

    def __len__(self) -> int:
        return self._count

    @property
    def sources(self) -> dict[str, str]:
        """``{file name: sha256}`` of every indexed PDF."""
        return dict(self._sources)

    # ------------------------------------------------------------------ writing
    def add(self, chunks: Sequence[Chunk], vectors: Sequence[Sequence[float]]) -> None:
        """Store chunks with their vectors (persisted immediately)."""
        if len(chunks) != len(vectors):
            raise RAGIndexError(f"Got {len(chunks)} chunks but {len(vectors)} vectors.")
        if not chunks:
            return
        size = len(vectors[0])
        if size == 0 or any(len(v) != size for v in vectors):
            raise RAGIndexError("Embedder returned vectors of inconsistent length.")
        if self.dimension is not None and size != self.dimension:
            raise RAGIndexError(f"Vector size {size} does not match the index ({self.dimension}); "
                                "use the same embedding model as at indexing time.")
        if any(not any(v) for v in vectors):
            raise RAGIndexError("Embedder returned an all-zero vector; cosine search needs non-zero vectors.")
        self._add(chunks, vectors)
        self.dimension = size
        self._count += len(chunks)
        for c in chunks:
            self._sources[c.source] = c.source_sha256
        self._write_manifest()

    @abstractmethod
    def _add(self, chunks: Sequence[Chunk], vectors: Sequence[Sequence[float]]) -> None: ...

    @abstractmethod
    def search(self, query_vector: Sequence[float], top_k: int = 5) -> list[RetrievedChunk]:
        """Return up to ``top_k`` chunks by cosine similarity (1.0 = same direction), best first."""

    def close(self) -> None:
        """Release file handles (matters on Windows before deleting the folder)."""

    def _check_query(self, query_vector: Sequence[float], top_k: int) -> bool:
        if top_k < 1:
            raise RAGIndexError("top_k must be at least 1.")
        if not self._count:
            return False
        if self.dimension is not None and len(query_vector) != self.dimension:
            raise RAGIndexError(f"Query vector has size {len(query_vector)} but the index uses "
                                f"{self.dimension}; embedding model mismatch.")
        return any(query_vector)

    def _write_manifest(self) -> None:
        manifest = {"format": FORMAT_VERSION, "backend": self.backend, "embedder": self.embedder_spec,
                    "settings": self.settings, "chunk_count": self._count, "dimension": self.dimension,
                    "sources": self._sources}
        tmp = self.directory / "manifest.json.tmp"
        tmp.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
        os.replace(tmp, self.directory / "manifest.json")   # manifest is written last and atomically


class NumpyStore(VectorStore):
    """Exact cosine search over a NumPy matrix; chunks in ``chunks.json``, vectors in ``vectors.npy``."""

    backend = "numpy"

    def __init__(self, *args: Any, chunks: list[Chunk] | None = None, vectors: Any = None, **kw: Any) -> None:
        super().__init__(*args, **kw)
        self.chunks: list[Chunk] = chunks or []
        self._vectors = vectors

    def _add(self, chunks, vectors) -> None:
        np = _numpy()
        arr = np.asarray(vectors, dtype=np.float32)
        new_vectors = arr if self._vectors is None else np.vstack([self._vectors, arr])
        new_chunks = self.chunks + list(chunks)
        np.save(self.directory / "vectors.npy", new_vectors, allow_pickle=False)
        (self.directory / "chunks.json").write_text(
            json.dumps([c.to_dict() for c in new_chunks], ensure_ascii=False), encoding="utf-8")
        self.chunks, self._vectors = new_chunks, new_vectors

    def search(self, query_vector, top_k: int = 5) -> list[RetrievedChunk]:
        np = _numpy()
        if not self._check_query(query_vector, top_k):
            return []
        q = np.asarray(query_vector, dtype=np.float32)
        norms = np.linalg.norm(self._vectors, axis=1)
        norms[norms == 0.0] = 1.0
        scores = (self._vectors @ q) / (norms * float(np.linalg.norm(q)))
        order = np.argsort(-scores, kind="stable")[:top_k]
        return [RetrievedChunk(self.chunks[i], float(scores[i])) for i in order]

    @classmethod
    def _open(cls, directory: Path, manifest: dict[str, Any]) -> "NumpyStore":
        np = _numpy()
        try:
            chunks = [Chunk.from_dict(c) for c in
                      json.loads((directory / "chunks.json").read_text(encoding="utf-8"))]
            vectors = np.load(directory / "vectors.npy", allow_pickle=False)
        except (OSError, ValueError, TypeError, KeyError) as exc:
            raise RAGIndexError(f"The index at {directory} is damaged or incomplete: {exc}") from exc
        if len(chunks) != len(vectors) or len(chunks) != manifest.get("chunk_count"):
            raise RAGIndexError(f"The index at {directory} is inconsistent (chunk and vector counts differ).")
        return cls(directory, manifest["embedder"], manifest.get("settings"), manifest.get("sources"),
                   len(chunks), manifest.get("dimension"), chunks=chunks, vectors=vectors if len(chunks) else None)


class ChromaStore(VectorStore):
    """Chroma persistent collection (cosine HNSW). Supplies its own vectors; never downloads a model."""

    backend = "chroma"

    def __init__(self, *args: Any, **kw: Any) -> None:
        super().__init__(*args, **kw)
        chromadb = _chromadb()
        from chromadb.config import Settings
        try:
            self._client = chromadb.PersistentClient(
                path=str(self.directory / "chroma"),
                settings=Settings(anonymized_telemetry=False, allow_reset=False))
            self._col = self._client.get_or_create_collection(
                COLLECTION, metadata={"hnsw:space": "cosine"}, embedding_function=None)
        except Exception as exc:
            raise RAGIndexError(f"Could not open the Chroma database in {self.directory / 'chroma'}: {exc}") from exc

    def _add(self, chunks, vectors) -> None:
        try:
            for i in range(0, len(chunks), _CHROMA_BATCH):
                part = chunks[i:i + _CHROMA_BATCH]
                self._col.add(
                    ids=[c.chunk_id for c in part],
                    embeddings=[[float(x) for x in v] for v in vectors[i:i + _CHROMA_BATCH]],
                    documents=[c.text for c in part],
                    metadatas=[{"source": c.source, "page": c.page, "chunk_index": c.chunk_index,
                                "start": c.start, "end": c.end, "source_sha256": c.source_sha256}
                               for c in part])
        except Exception as exc:
            raise RAGIndexError(f"Chroma could not store the chunks: {exc}") from exc

    def search(self, query_vector, top_k: int = 5) -> list[RetrievedChunk]:
        if not self._check_query(query_vector, top_k):
            return []
        try:
            res = self._col.query(query_embeddings=[[float(x) for x in query_vector]],
                                  n_results=min(top_k, self._count),
                                  include=["documents", "metadatas", "distances"])
        except Exception as exc:
            raise RAGIndexError(f"Chroma search failed: {exc}") from exc
        out: list[RetrievedChunk] = []
        for text, meta, dist in zip(res["documents"][0], res["metadatas"][0], res["distances"][0]):
            chunk = Chunk(source=meta["source"], page=int(meta["page"]), chunk_index=int(meta["chunk_index"]),
                          start=int(meta["start"]), end=int(meta["end"]), text=text,
                          source_sha256=meta.get("source_sha256", ""))
            out.append(RetrievedChunk(chunk, 1.0 - float(dist)))   # cosine distance -> similarity
        return out

    def close(self) -> None:
        try:
            self._client._system.stop()
        except Exception:  # pragma: no cover - best effort
            pass
        _clear_chroma_cache()

    @classmethod
    def _open(cls, directory: Path, manifest: dict[str, Any]) -> "ChromaStore":
        store = cls(directory, manifest["embedder"], manifest.get("settings"), manifest.get("sources"),
                    int(manifest.get("chunk_count", 0)), manifest.get("dimension"))
        actual = store._col.count()
        if actual != store._count:
            store.close()
            raise RAGIndexError(f"The index at {directory} is inconsistent: manifest lists {store._count} "
                                f"chunk(s) but the database holds {actual}. Re-index with --overwrite.")
        return store


def create_store(directory: PathLike, embedder_spec: dict[str, Any], settings: dict[str, Any] | None = None,
                 backend: str = DEFAULT_BACKEND) -> VectorStore:
    """Create an empty index in ``directory`` (which must not exist or must be empty)."""
    if backend not in BACKENDS:
        raise RAGIndexError(f"Unknown vector store {backend!r}; choose one of {', '.join(BACKENDS)}.")
    d = Path(directory)
    if d.exists() and (not d.is_dir() or any(d.iterdir())):
        raise RAGIndexError(f"Index folder {d} already exists and is not empty. "
                            "Choose a new folder, or opt in to replacing it.")
    d.mkdir(parents=True, exist_ok=True)
    cls = ChromaStore if backend == "chroma" else NumpyStore
    store = cls(d, embedder_spec, settings)
    store._write_manifest()
    return store


def open_store(directory: PathLike) -> VectorStore:
    """Open an existing index folder, checking its manifest."""
    d = Path(directory)
    man = d / "manifest.json"
    if not d.is_dir() or not man.is_file():
        raise RAGIndexError(f"No RAG index found at {d}. Build one with 'pdf-toolkit rag index'.")
    try:
        manifest = json.loads(man.read_text(encoding="utf-8"))
        if not isinstance(manifest, dict):
            raise ValueError("manifest is not an object")
    except (OSError, ValueError) as exc:
        raise RAGIndexError(f"The index at {d} is damaged or incomplete: {exc}") from exc
    if manifest.get("format") != FORMAT_VERSION:
        raise RAGIndexError(
            f"The index at {d} uses format {manifest.get('format')!r}, but this version needs "
            f"{FORMAT_VERSION}. Indexes from the old word-matching version cannot be reused: "
            "rebuild it with 'pdf-toolkit rag index ... --overwrite'.")
    backend = manifest.get("backend")
    if backend not in BACKENDS or "embedder" not in manifest:
        raise RAGIndexError(f"The index at {d} has an unreadable manifest (backend {backend!r}).")
    cls = ChromaStore if backend == "chroma" else NumpyStore
    return cls._open(d, manifest)


def remove_index(directory: PathLike) -> None:
    """Delete an index folder (only if it holds a manifest.json)."""
    d = Path(directory)
    if (d / "manifest.json").is_file():
        _clear_chroma_cache()
        shutil.rmtree(d)
