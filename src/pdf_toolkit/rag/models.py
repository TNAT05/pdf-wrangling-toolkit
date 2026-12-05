"""Plain data classes shared by the RAG modules. Every chunk keeps its source and page."""
from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any


@dataclass(frozen=True)
class Chunk:
    """A piece of text from one page of one PDF.

    ``source`` is the PDF file name (not the full path, so indexes stay portable and do
    not leak folder names); ``page`` is 1-based. A chunk never spans two pages, so the
    page number is always exact.
    """

    source: str
    page: int
    chunk_index: int      # 0-based position of the chunk within its page
    start: int            # character offsets within the page text
    end: int
    text: str
    source_sha256: str = ""

    @property
    def chunk_id(self) -> str:
        return f"{self.source}#p{self.page}c{self.chunk_index}"

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "Chunk":
        return cls(**data)


@dataclass(frozen=True)
class RetrievedChunk:
    """A chunk returned by a search, with its similarity score (higher is closer)."""

    chunk: Chunk
    score: float


@dataclass(frozen=True)
class Citation:
    """Where an answer came from. Built from stored metadata, never from model output."""

    number: int           # the [n] marker used in the answer text
    source: str
    page: int
    score: float
    excerpt: str          # quoted text from the retrieved chunk

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class Answer:
    """Result of asking a question.

    ``supported`` is False when the retrieved text did not justify an answer; then
    ``citations`` is empty and ``retrieved`` only shows the closest (rejected) passages.
    """

    question: str
    answer: str
    supported: bool
    citations: list[Citation] = field(default_factory=list)
    retrieved: list[RetrievedChunk] = field(default_factory=list)
    reason: str = ""
    warnings: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "question": self.question, "answer": self.answer, "supported": self.supported,
            "reason": self.reason, "warnings": self.warnings,
            "citations": [c.to_dict() for c in self.citations],
            "retrieved": [{"source": r.chunk.source, "page": r.chunk.page,
                           "chunk_id": r.chunk.chunk_id, "score": r.score} for r in self.retrieved],
        }
