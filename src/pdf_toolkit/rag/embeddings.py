"""Embedder interface. Real embeddings come from a local Ollama model (see ``ollama.py``).

An embedder turns text into a vector so that passages with similar *meaning* get nearby
vectors, even when they share no words ("refund" vs "reimbursement"). Tests plug in a fake
embedder that implements the same small protocol.
"""
from __future__ import annotations

from typing import Any, Protocol, Sequence, runtime_checkable

from ..exceptions import RAGIndexError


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


def embedder_from_spec(spec: dict[str, Any], base_url: str | None = None,
                       timeout: float = 120.0) -> Embedder:
    """Recreate the embedder an index was built with (an Ollama model) from its manifest."""
    if spec.get("type") == "ollama" and spec.get("model"):
        from .ollama import OllamaEmbedder
        return OllamaEmbedder(str(spec["model"]), base_url, timeout, dimension=spec.get("dimension"))
    raise RAGIndexError(
        f"This index was built with embedder {spec!r}, which the command line cannot recreate. "
        "Use the Python API and pass the same embedder to RAGIndex.load(), or re-index with "
        "'pdf-toolkit rag index ... --overwrite'.")
