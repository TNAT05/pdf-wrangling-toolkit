"""Local Ollama client, embedder and answer model (standard library only).

Ollama (https://ollama.com) is a separate program that runs language and embedding models on
your own computer. This module talks to it over HTTP using only ``urllib``, so no extra Python
package is needed. The server address must be a loopback address (``localhost``, ``127.0.0.1``
or ``[::1]``): document text and questions can never be sent to another machine by accident.
Nothing here downloads a model; pull models yourself with ``ollama pull <name>``.
"""
from __future__ import annotations

import json
import math
import os
import urllib.error
import urllib.request
from typing import Any, Sequence
from urllib.parse import urlparse

from ..exceptions import RAGDependencyError, RAGError

DEFAULT_OLLAMA_URL = "http://localhost:11434"
DEFAULT_EMBED_MODEL = "nomic-embed-text"
DEFAULT_CHAT_MODEL = "llama3.1:8b"
ENV_URL = "PDF_TOOLKIT_OLLAMA_URL"
ENV_EMBED_MODEL = "PDF_TOOLKIT_EMBED_MODEL"
ENV_CHAT_MODEL = "PDF_TOOLKIT_CHAT_MODEL"
LOOPBACK_HOSTS = ("localhost", "127.0.0.1", "::1")
EMBED_BATCH = 32


def default_url() -> str:
    """Ollama base URL: ``$PDF_TOOLKIT_OLLAMA_URL`` or the standard local address."""
    return os.environ.get(ENV_URL) or DEFAULT_OLLAMA_URL


def default_embed_model() -> str:
    """Embedding model name: ``$PDF_TOOLKIT_EMBED_MODEL`` or ``nomic-embed-text``."""
    return os.environ.get(ENV_EMBED_MODEL) or DEFAULT_EMBED_MODEL


def default_chat_model() -> str:
    """Answer model name: ``$PDF_TOOLKIT_CHAT_MODEL`` or ``llama3.1:8b``."""
    return os.environ.get(ENV_CHAT_MODEL) or DEFAULT_CHAT_MODEL


def validate_local_url(url: str) -> str:
    """Return ``url`` without a trailing slash, or raise RAGError unless it is a loopback http URL."""
    try:
        parsed = urlparse(url)
        host = parsed.hostname
    except ValueError:
        raise RAGError(f"{url!r} is not a valid Ollama URL.") from None
    if parsed.scheme != "http" or host not in LOOPBACK_HOSTS:
        raise RAGError(f"Refusing Ollama URL {url!r}: only http://localhost, http://127.0.0.1 or "
                       "http://[::1] are accepted so document text stays on this computer.")
    return url.rstrip("/")


class OllamaClient:
    """Minimal JSON-over-HTTP client for a local Ollama server."""

    def __init__(self, base_url: str | None = None, timeout: float = 120.0) -> None:
        self.base_url = validate_local_url(base_url or default_url())
        self.timeout = timeout

    def request(self, path: str, payload: dict[str, Any] | None = None, *, model: str = "") -> dict[str, Any]:
        """POST ``payload`` (or GET when None) and return the decoded JSON object.

        Failures become :class:`RAGDependencyError` (server unreachable) or :class:`RAGError`
        (HTTP error, unreadable reply) with a message that says what to do next.
        """
        url = self.base_url + path
        if payload is None:
            req = urllib.request.Request(url)
        else:
            req = urllib.request.Request(url, data=json.dumps(payload).encode("utf-8"),
                                         headers={"Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                data = json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            detail = ""
            try:
                body = json.loads(exc.read().decode("utf-8", "replace"))
                detail = f" ({body.get('error')})" if isinstance(body, dict) and body.get("error") else ""
            except (ValueError, OSError):
                pass
            hint = f" Is the model installed? Try: ollama pull {model}" if exc.code == 404 and model else ""
            raise RAGError(f"Ollama returned HTTP {exc.code} for {path}{detail}.{hint}") from exc
        except (urllib.error.URLError, TimeoutError, ConnectionError, OSError) as exc:
            raise RAGDependencyError(
                f"Could not reach Ollama at {self.base_url} ({exc}). Install it from ollama.com, "
                "start it (the desktop app or 'ollama serve'), then try again.") from exc
        except ValueError as exc:
            raise RAGError(f"Ollama sent an unreadable reply for {path}: {exc}") from exc
        if not isinstance(data, dict):
            raise RAGError(f"Ollama's reply for {path} was not a JSON object.")
        return data

    def available_models(self) -> list[str]:
        """Names of the models already installed in Ollama (``GET /api/tags``)."""
        data = self.request("/api/tags")
        return [str(m.get("name", "")) for m in data.get("models", []) if isinstance(m, dict)]


def _normalise(vec: Sequence[float]) -> list[float]:
    norm = math.sqrt(sum(v * v for v in vec))
    return [v / norm for v in vec] if norm else list(vec)


class OllamaEmbedder:
    """Semantic embeddings from a local Ollama embedding model (``POST /api/embed``).

    Vectors are L2-normalised. The vector size is learned from the model on first use.
    """

    def __init__(self, model: str | None = None, base_url: str | None = None,
                 timeout: float = 120.0, dimension: int | None = None) -> None:
        self.model = (model or default_embed_model()).strip()
        if not self.model:
            raise RAGError("An Ollama embedding model name is required (for example 'nomic-embed-text').")
        self.client = OllamaClient(base_url, timeout)
        self.name = f"ollama:{self.model}"
        self._dimension = dimension

    @property
    def dimension(self) -> int:
        """Vector size; asks the model once (with a short probe text) if not yet known."""
        if self._dimension is None:
            self._dimension = len(self.embed(["dimension probe"])[0])
        return self._dimension

    def spec(self) -> dict[str, Any]:
        return {"type": "ollama", "model": self.model, "dimension": self.dimension}

    def embed(self, texts: Sequence[str]) -> list[list[float]]:
        out: list[list[float]] = []
        for i in range(0, len(texts), EMBED_BATCH):
            batch = list(texts[i:i + EMBED_BATCH])
            data = self.client.request("/api/embed", {"model": self.model, "input": batch}, model=self.model)
            vectors = data.get("embeddings")
            if (not isinstance(vectors, list) or len(vectors) != len(batch)
                    or not all(isinstance(v, list) and v for v in vectors)):
                raise RAGError(f"Ollama model {self.model!r} did not return one embedding per text. "
                               "Is it an embedding model (for example nomic-embed-text)?")
            for v in vectors:
                if len(v) != len(vectors[0]) or not all(isinstance(x, (int, float)) and math.isfinite(x) for x in v):
                    raise RAGError(f"Ollama model {self.model!r} returned malformed embeddings.")
            out.extend(_normalise([float(x) for x in v]) for v in vectors)
        if out and self._dimension is None:
            self._dimension = len(out[0])
        elif out and len(out[0]) != self._dimension:
            raise RAGError(f"Embedding size changed from {self._dimension} to {len(out[0])}; "
                           "was the model replaced while running?")
        return out


class OllamaLLM:
    """Writes answers with a local Ollama chat model (``POST /api/generate``, temperature 0)."""

    def __init__(self, model: str | None = None, base_url: str | None = None,
                 timeout: float = 120.0, temperature: float = 0.0) -> None:
        self.model = (model or default_chat_model()).strip()
        if not self.model:
            raise RAGError("An Ollama chat model name is required (for example 'llama3.1:8b').")
        self.client = OllamaClient(base_url, timeout)
        self.temperature = temperature
        self.name = f"ollama:{self.model}"

    def generate(self, prompt: str) -> str:
        data = self.client.request("/api/generate", {
            "model": self.model, "prompt": prompt, "stream": False,
            "options": {"temperature": self.temperature}}, model=self.model)
        reply = data.get("response")
        if not isinstance(reply, str):
            raise RAGError("Ollama's reply had no 'response' text.")
        return reply
