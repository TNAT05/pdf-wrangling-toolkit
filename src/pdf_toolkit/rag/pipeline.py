"""Indexing and question answering on top of the chunker, embedder, store and LLM."""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Sequence

from .._common import PathLike
from ..exceptions import RAGError, RAGIndexError
from .chunking import (DEFAULT_CHUNK_OVERLAP, DEFAULT_CHUNK_SIZE, chunk_pdf,
                       validate_chunk_params)
from .embeddings import Embedder, HashingEmbedder, embedder_from_spec
from .llm import INSUFFICIENT, LLM, build_prompt, extractive_answer
from .models import Answer, Chunk, Citation, RetrievedChunk
from .store import VectorStore

DEFAULT_TOP_K = 4
DEFAULT_MIN_SCORE = 0.12   # tuned for HashingEmbedder; real models need their own value
NOT_SUPPORTED = "The indexed documents do not contain enough information to answer this question."
_BATCH = 64
_MARKER = re.compile(r"\[(\d+(?:\s*,\s*\d+)*)\]")


@dataclass
class IndexReport:
    """What an indexing run did."""

    index_dir: Path
    added_sources: list[str] = field(default_factory=list)
    skipped_sources: list[str] = field(default_factory=list)   # already indexed (same content)
    chunks_added: int = 0
    total_chunks: int = 0
    empty_pages: dict[str, list[int]] = field(default_factory=dict)

    def to_dict(self) -> dict:
        return {"index_dir": str(self.index_dir), "added_sources": self.added_sources,
                "skipped_sources": self.skipped_sources, "chunks_added": self.chunks_added,
                "total_chunks": self.total_chunks, "empty_pages": self.empty_pages}


def _embed_all(embedder: Embedder, texts: Sequence[str]) -> list[list[float]]:
    vectors: list[list[float]] = []
    for i in range(0, len(texts), _BATCH):
        part = embedder.embed(texts[i:i + _BATCH])
        if len(part) != len(texts[i:i + _BATCH]):
            raise RAGError("The embedder returned a different number of vectors than texts.")
        vectors.extend(part)
    return vectors


def build_index(pdfs: Sequence[PathLike], index_dir: PathLike, *,
                embedder: Embedder | None = None,
                chunk_size: int = DEFAULT_CHUNK_SIZE, overlap: int = DEFAULT_CHUNK_OVERLAP,
                overwrite: bool = False, append: bool = False,
                password: str | None = None) -> IndexReport:
    """Index one or more PDFs into ``index_dir``.

    By default the folder must not exist (or be empty). ``append=True`` adds to an existing
    index (same embedder required; PDFs with identical content are skipped);
    ``overwrite=True`` replaces an existing index. The two cannot be combined.
    Nothing is written if no PDF yields any text.
    """
    if not pdfs:
        raise RAGError("Give at least one PDF to index.")
    if append and overwrite:
        raise RAGError("Choose either append or overwrite, not both.")
    validate_chunk_params(chunk_size, overlap)
    d = Path(index_dir)
    emb = embedder or HashingEmbedder()

    if append and (d / "manifest.json").is_file():
        store = VectorStore.load(d)
        if store.embedder_spec != emb.spec():
            raise RAGIndexError(f"Embedder mismatch: the index uses {store.embedder_spec}, "
                                f"but {emb.spec()} was supplied.")
        chunk_size = store.settings.get("chunk_size", chunk_size)
        overlap = store.settings.get("overlap", overlap)
    else:
        if append:
            raise RAGIndexError(f"No index at {d} to append to; drop the append option to create one.")
        store = VectorStore(emb.spec(), {"chunk_size": chunk_size, "overlap": overlap})
        if d.exists() and (not d.is_dir() or any(d.iterdir())) and not overwrite:
            raise RAGIndexError(f"Index folder {d} already exists and is not empty. "
                                "Choose a new folder, or opt in to replacing it.")

    report = IndexReport(index_dir=d)
    existing = dict(store.sources)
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
        if report.skipped_sources and not report.added_sources:
            report.total_chunks = len(store)
            return report
        raise RAGError("No text could be extracted from the given PDF(s) (scanned pages need "
                       "OCR first: see 'pdf-toolkit ocr searchable'). No index was written.")
    store.add(pending, _embed_all(emb, [c.text for c in pending]))
    store.save(d, overwrite=overwrite or append)
    report.chunks_added, report.total_chunks = len(pending), len(store)
    return report


class RAGIndex:
    """A loaded index you can query."""

    def __init__(self, store: VectorStore, embedder: Embedder) -> None:
        if store.embedder_spec != embedder.spec():
            raise RAGIndexError(f"Embedder mismatch: the index uses {store.embedder_spec}, "
                                f"but {embedder.spec()} was supplied.")
        self.store, self.embedder = store, embedder

    @classmethod
    def load(cls, index_dir: PathLike, embedder: Embedder | None = None) -> "RAGIndex":
        """Load an index; the built-in embedder is recreated from the manifest when omitted."""
        store = VectorStore.load(index_dir)
        return cls(store, embedder or embedder_from_spec(store.embedder_spec))

    def retrieve(self, question: str, top_k: int = DEFAULT_TOP_K) -> list[RetrievedChunk]:
        """Return the ``top_k`` closest chunks (no score threshold applied)."""
        if not question or not question.strip():
            raise RAGError("The question is empty.")
        vec = self.embedder.embed([question])[0]
        return self.store.search(vec, top_k)

    def ask(self, question: str, llm: LLM | None = None, *, top_k: int = DEFAULT_TOP_K,
            min_score: float = DEFAULT_MIN_SCORE) -> Answer:
        """Answer from the indexed PDFs, or say that they do not support an answer.

        Steps: retrieve; drop passages scoring below ``min_score`` (if none remain the
        question is declared unsupported *without calling the LLM*); generate (LLM, or
        the local extractive quoter when ``llm`` is None); re-check the reply. Citations
        are built from stored metadata for passage numbers the reply actually used;
        numbers that do not exist are removed, and a reply with no valid citation is
        rejected as unsupported.
        """
        retrieved = self.retrieve(question, top_k)
        usable = [r for r in retrieved if r.score >= min_score]
        if not usable:
            best = f"{retrieved[0].score:.2f}" if retrieved else "n/a"
            return Answer(question, NOT_SUPPORTED, False, [], retrieved,
                          reason=f"No passage reached the minimum relevance score "
                                 f"{min_score:.2f} (best: {best}).")
        warnings: list[str] = []
        if llm is None:
            text, used = extractive_answer(question, usable)
            if not text:
                return Answer(question, NOT_SUPPORTED, False, [], retrieved,
                              reason="Retrieved passages share no content words with the question.")
        else:
            try:
                reply = llm.generate(build_prompt(question, usable))
            except RAGError:
                raise
            except Exception as exc:  # provider errors are provider-specific
                raise RAGError(f"The LLM call failed: {type(exc).__name__}: {exc}") from exc
            if not isinstance(reply, str) or not reply.strip() or INSUFFICIENT in reply:
                return Answer(question, NOT_SUPPORTED, False, [], retrieved,
                              reason="The model reported that the passages do not answer the question.")
            text, used, bad = _check_markers(reply.strip(), len(usable))
            if bad:
                warnings.append(f"Removed citation marker(s) for non-existent passage(s): "
                                f"{sorted(bad)}.")
            if not used:
                return Answer(question, NOT_SUPPORTED, False, [], retrieved,
                              reason="The model's answer cited no retrieved passage, so it was rejected.",
                              warnings=warnings)
        citations = [Citation(n, usable[n - 1].chunk.source, usable[n - 1].chunk.page,
                              usable[n - 1].score, usable[n - 1].chunk.text) for n in used]
        return Answer(question, text, True, citations, retrieved, warnings=warnings)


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
