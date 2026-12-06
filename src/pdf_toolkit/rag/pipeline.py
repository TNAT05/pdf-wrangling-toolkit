"""Indexing and grounded question answering on top of the chunker, embedder, store and LLM."""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Sequence

from .._common import PathLike
from ..exceptions import RAGError, RAGIndexError
from .chunking import (DEFAULT_CHUNK_OVERLAP, DEFAULT_CHUNK_SIZE, chunk_pdf,
                       validate_chunk_params)
from .embeddings import Embedder, embedder_from_spec
from .llm import INSUFFICIENT, LLM, build_prompt, build_retry_prompt
from .models import Answer, Chunk, Citation, RetrievedChunk
from .store import DEFAULT_BACKEND, VectorStore, create_store, open_store, remove_index

DEFAULT_TOP_K = 4
# Coarse pre-filter only: drops passages that are clearly unrelated. Cosine scores differ a lot
# between embedding models, so tune it for yours (see docs/rag-guide.md). The LLM and the
# citation check make the real support decision.
DEFAULT_MIN_SCORE = 0.30
NOT_SUPPORTED = "The indexed documents do not contain enough information to answer this question."
_BATCH = 64
_MARKER = re.compile(r"\[(\d+(?:\s*,\s*\d+)*)\]")


@dataclass
class IndexReport:
    """What an indexing run did."""

    index_dir: Path
    backend: str = ""
    embedder: dict[str, Any] = field(default_factory=dict)
    added_sources: list[str] = field(default_factory=list)
    skipped_sources: list[str] = field(default_factory=list)   # already indexed (same content)
    chunks_added: int = 0
    total_chunks: int = 0
    empty_pages: dict[str, list[int]] = field(default_factory=dict)
    replaced_existing: bool = False

    def to_dict(self) -> dict:
        return {"index_dir": str(self.index_dir), "backend": self.backend, "embedder": self.embedder,
                "added_sources": self.added_sources, "skipped_sources": self.skipped_sources,
                "chunks_added": self.chunks_added, "total_chunks": self.total_chunks,
                "empty_pages": self.empty_pages, "replaced_existing": self.replaced_existing}


def _embed_all(embedder: Embedder, texts: Sequence[str]) -> list[list[float]]:
    vectors: list[list[float]] = []
    for i in range(0, len(texts), _BATCH):
        batch = texts[i:i + _BATCH]
        try:
            part = embedder.embed(batch)
        except RAGError:
            raise
        except Exception as exc:  # embedder-specific failures
            raise RAGError(f"The embedder failed: {type(exc).__name__}: {exc}") from exc
        if len(part) != len(batch):
            raise RAGError("The embedder returned a different number of vectors than texts.")
        vectors.extend(part)
    return vectors


def build_index(pdfs: Sequence[PathLike], index_dir: PathLike, *,
                embedder: Embedder | None = None,
                chunk_size: int = DEFAULT_CHUNK_SIZE, overlap: int = DEFAULT_CHUNK_OVERLAP,
                overwrite: bool = False, append: bool = False,
                password: str | None = None, backend: str = DEFAULT_BACKEND) -> IndexReport:
    """Index one or more PDFs into ``index_dir``: extract, chunk, embed, store.

    ``embedder`` defaults to a local Ollama embedding model. Re-indexing is explicit:

    * default: the folder must not exist (or be empty), otherwise nothing happens;
    * ``append=True`` adds to an existing index (same embedding model required; the stored
      chunk settings win; PDFs with identical content are skipped);
    * ``overwrite=True`` replaces an existing *index* folder (never an unrelated folder).

    The two options cannot be combined. All extraction and embedding happens before anything
    on disk is touched, so a failure (Ollama stopped, unreadable PDF, no text) leaves an
    existing index as it was.
    """
    if not pdfs:
        raise RAGError("Give at least one PDF to index.")
    if append and overwrite:
        raise RAGError("Choose either append or overwrite, not both.")
    validate_chunk_params(chunk_size, overlap)
    if embedder is None:
        from .ollama import OllamaEmbedder
        embedder = OllamaEmbedder()
    d = Path(index_dir)

    store: VectorStore | None = None
    if append:
        if not (d / "manifest.json").is_file():
            raise RAGIndexError(f"No index at {d} to append to; drop the append option to create one.")
        store = open_store(d)
        try:
            if store.embedder_spec != embedder.spec():
                raise RAGIndexError(f"Embedding model mismatch: the index uses {store.embedder_spec}, "
                                    f"but {embedder.spec()} was supplied. Use the same model, or re-index "
                                    "with --overwrite.")
        except Exception:
            store.close()
            raise
        chunk_size = store.settings.get("chunk_size", chunk_size)
        overlap = store.settings.get("overlap", overlap)
        backend = store.backend
    elif d.exists() and (not d.is_dir() or any(d.iterdir())):
        if not overwrite:
            raise RAGIndexError(f"Index folder {d} already exists and is not empty. "
                                "Choose a new folder, or opt in to replacing it.")
        if not (d / "manifest.json").is_file():
            raise RAGIndexError(f"{d} is not a RAG index folder (no manifest.json); refusing to overwrite it.")

    try:
        report = IndexReport(index_dir=d)
        existing = dict(store.sources) if store else {}
        pending: list[Chunk] = []
        seen_now: dict[str, str] = {}
        for pdf in pdfs:
            res = chunk_pdf(pdf, chunk_size, overlap, password)
            known = existing.get(res.source) or seen_now.get(res.source)
            if known == res.sha256:
                report.skipped_sources.append(res.source)
                continue
            if known is not None:
                raise RAGIndexError(f"A different file named {res.source!r} is already in this index; "
                                    "rename one of them so citations stay unambiguous.")
            seen_now[res.source] = res.sha256
            report.added_sources.append(res.source)
            if res.empty_pages:
                report.empty_pages[res.source] = res.empty_pages
            pending.extend(res.chunks)
        if not pending:
            if report.skipped_sources and not report.added_sources and store:
                report.total_chunks, report.backend, report.embedder = len(store), store.backend, store.embedder_spec
                return report
            raise RAGError("No text could be extracted from the given PDF(s) (scanned pages need "
                           "OCR first: see 'pdf-toolkit ocr searchable'). No index was written.")
        vectors = _embed_all(embedder, [c.text for c in pending])
        spec = embedder.spec()
        if store is None:
            if d.exists() and any(d.iterdir()):    # overwrite, already validated above
                remove_index(d)
                report.replaced_existing = True
            store = create_store(d, spec, {"chunk_size": chunk_size, "overlap": overlap}, backend)
        store.add(pending, vectors)
        report.chunks_added, report.total_chunks = len(pending), len(store)
        report.backend, report.embedder = store.backend, store.embedder_spec
        return report
    finally:
        if store is not None:
            store.close()


class RAGIndex:
    """A loaded index you can query."""

    def __init__(self, store: VectorStore, embedder: Embedder) -> None:
        if store.embedder_spec != embedder.spec():
            raise RAGIndexError(f"Embedding model mismatch: the index uses {store.embedder_spec}, "
                                f"but {embedder.spec()} was supplied.")
        self.store, self.embedder = store, embedder

    @classmethod
    def load(cls, index_dir: PathLike, embedder: Embedder | None = None, *,
             base_url: str | None = None, timeout: float = 120.0) -> "RAGIndex":
        """Load an index. The embedding model recorded in the index is recreated (as a local
        Ollama model at ``base_url``) when ``embedder`` is omitted."""
        store = open_store(index_dir)
        try:
            return cls(store, embedder or embedder_from_spec(store.embedder_spec, base_url, timeout))
        except Exception:
            store.close()
            raise

    def close(self) -> None:
        """Release the underlying database."""
        self.store.close()

    def retrieve(self, question: str, top_k: int = DEFAULT_TOP_K) -> list[RetrievedChunk]:
        """Return the ``top_k`` chunks closest in meaning to the question (no threshold applied)."""
        if not question or not question.strip():
            raise RAGError("The question is empty.")
        try:
            vec = self.embedder.embed([question])[0]
        except RAGError:
            raise
        except Exception as exc:
            raise RAGError(f"The embedder failed: {type(exc).__name__}: {exc}") from exc
        return self.store.search(vec, top_k)

    def ask(self, question: str, llm: LLM, *, top_k: int = DEFAULT_TOP_K,
            min_score: float = DEFAULT_MIN_SCORE) -> Answer:
        """Answer from the indexed PDFs, or say that they do not support an answer.

        Steps: embed the question and retrieve the closest chunks; drop passages scoring
        below ``min_score`` (if none remain the question is declared unsupported *without
        calling the LLM*); send the question plus the numbered passages to ``llm``; re-check
        the reply. Citations are built from stored metadata for passage numbers the reply
        actually used; numbers that do not exist are removed, and a reply with no valid
        citation is rejected as unsupported.
        """
        retrieved = self.retrieve(question, top_k)
        usable = [r for r in retrieved if r.score >= min_score]
        if not usable:
            best = f"{retrieved[0].score:.2f}" if retrieved else "n/a"
            return Answer(question, NOT_SUPPORTED, False, [], retrieved,
                          reason=f"No passage reached the minimum relevance score "
                                 f"{min_score:.2f} (best: {best}).")
        warnings: list[str] = []
        prompt = build_prompt(question, usable)
        reply = self._generate(llm, prompt)
        if _is_marker_only(reply):
            # Small models sometimes answer with just "[1]". Retry once with a firmer prompt.
            warnings.append("The model first replied with only a citation marker; asked again once.")
            reply = self._generate(llm, build_retry_prompt(prompt))
            if _is_marker_only(reply):
                return Answer(question, NOT_SUPPORTED, False, [], retrieved,
                              reason="The model returned only citation markers and no answer text, "
                                     "even after one retry, so no answer is given. Try a larger chat model.",
                              warnings=warnings)
        if not isinstance(reply, str) or not reply.strip() or INSUFFICIENT in reply:
            return Answer(question, NOT_SUPPORTED, False, [], retrieved,
                          reason="The model reported that the passages do not answer the question.")
        text, used, bad = _check_markers(reply.strip(), len(usable))
        if bad:
            warnings.append(f"Removed citation marker(s) for non-existent passage(s): {sorted(bad)}.")
        if not used:
            return Answer(question, NOT_SUPPORTED, False, [], retrieved,
                          reason="The model's answer cited no retrieved passage, so it was rejected.",
                          warnings=warnings)
        citations = [Citation(n, usable[n - 1].chunk.source, usable[n - 1].chunk.page,
                              usable[n - 1].score, usable[n - 1].chunk.text) for n in used]
        return Answer(question, text, True, citations, retrieved, warnings=warnings)


    @staticmethod
    def _generate(llm: LLM, prompt: str) -> str:
        try:
            return llm.generate(prompt)
        except RAGError:
            raise
        except Exception as exc:  # provider errors are provider-specific
            raise RAGError(f"The LLM call failed: {type(exc).__name__}: {exc}") from exc


def _is_marker_only(reply: object) -> bool:
    """True for a reply that has citation markers but no words once they are removed (e.g. "[1]")."""
    return (isinstance(reply, str) and bool(_MARKER.search(reply))
            and not re.sub(r"[\s.,;:!?-]+", "", _MARKER.sub("", reply)))


def _check_markers(reply: str, available: int) -> tuple[str, list[int], set[int]]:
    """Keep ``[n]`` markers that exist, strip the rest. Returns (text, used numbers, invalid)."""
    used: set[int] = set()
    invalid: set[int] = set()

    def fix(m: re.Match) -> str:
        nums = [int(x) for x in re.split(r"\s*,\s*", m.group(1))]
        good = [n for n in nums if 1 <= n <= available]
        invalid.update(n for n in nums if not 1 <= n <= available)
        used.update(good)
        return "".join(f"[{n}]" for n in good)

    text = re.sub(r"\s{2,}", " ", _MARKER.sub(fix, reply)).strip()
    return text, sorted(used), invalid
