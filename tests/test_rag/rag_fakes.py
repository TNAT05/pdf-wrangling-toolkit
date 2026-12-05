"""Deterministic stand-ins for Ollama, used by the ordinary (offline) RAG tests.

``FakeEmbedder`` is a tiny *concept* embedder: synonyms map to the same dimension, so
"reimbursed" and "refund" are close although they share no letters. That lets tests prove
retrieval does not depend on shared words, with no model, network or randomness.
``FakeOllamaServer`` serves the same behaviour over real HTTP on 127.0.0.1, so the toolkit's
actual Ollama client code (requests, parsing, error handling) is exercised.
"""
from __future__ import annotations

import http.server
import json
import math
import re
import threading
from typing import Any, Sequence

CONCEPTS: dict[str, set[str]] = {
    "refund": {"refund", "refunds", "reimburse", "reimbursed", "reimbursement", "repaid", "money"},
    "time": {"days", "day", "weeks", "long", "quickly", "fast", "duration", "soon", "hours"},
    "warranty": {"warranty", "guarantee", "guaranteed", "coverage", "covers", "covered"},
    "defect": {"defects", "defect", "faulty", "broken", "malfunction", "malfunctions"},
    "shipping": {"shipping", "delivery", "shipped", "arrive", "arrives", "courier"},
    "fee": {"fee", "cost", "price", "charge", "dollars", "pay", "extra"},
}
_NAMES = sorted(CONCEPTS)
_WORD = re.compile(r"[a-z]+")
STOP = frozenset("a an and are as at be by do for from how i in is it of on or the to will with within what who "
                 "when where which does can my your you not".split())


def words(text: str) -> set[str]:
    """Lower-case words without stop words (used to prove two texts share no content words)."""
    return {w for w in _WORD.findall(text.lower()) if w not in STOP}


def concept_vector(text: str) -> list[float]:
    toks = _WORD.findall(text.lower())
    vec = [float(sum(t in CONCEPTS[name] for t in toks)) for name in _NAMES]
    vec.append(0.05)   # bias dimension keeps every vector non-zero
    norm = math.sqrt(sum(v * v for v in vec))
    return [v / norm for v in vec]


class FakeEmbedder:
    name = "fake-concepts"
    dimension = len(_NAMES) + 1

    def __init__(self) -> None:
        self.calls: list[list[str]] = []

    def spec(self) -> dict[str, Any]:
        return {"type": "fake", "model": self.name, "dimension": self.dimension}

    def embed(self, texts: Sequence[str]) -> list[list[float]]:
        self.calls.append(list(texts))
        return [concept_vector(t) for t in texts]


class FakeLLM:
    """Returns a canned reply and records the prompts it was given."""
    name = "fake-llm"

    def __init__(self, reply: str) -> None:
        self.reply, self.prompts = reply, []

    def generate(self, prompt: str) -> str:
        self.prompts.append(prompt)
        return self.reply


_PASSAGE = re.compile(r"^\[(\d+)\] \(source: [^)]*\)\n(.*)$", re.M)


def fake_answer(prompt: str) -> str:
    """Behaves like a well-behaved model: answers from the best passage or says INSUFFICIENT_CONTEXT."""
    question = prompt.rsplit("Question:", 1)[1].split("\nAnswer:")[0].strip()
    q = concept_vector(question)[:-1]
    best, best_n = 0.0, 0
    for n, text in _PASSAGE.findall(prompt):
        sim = sum(a * b for a, b in zip(q, concept_vector(text)[:-1]))
        if sim > best:
            best, best_n = sim, int(n)
    if best < 0.3:
        return "INSUFFICIENT_CONTEXT"
    text = dict(_PASSAGE.findall(prompt))[str(best_n)]
    return f"{text.split('. ')[0].rstrip('.')}. [{best_n}]"


class FakeOllamaServer:
    """A local HTTP server imitating /api/embed, /api/generate and /api/tags."""

    def __init__(self, models: Sequence[str] = ("fake-embed", "fake-chat")) -> None:
        self.models = list(models)
        self.requests: list[tuple[str, dict]] = []
        self.override: dict[str, Any] = {}     # path -> (status, body) to force a reply
        outer = self

        class Handler(http.server.BaseHTTPRequestHandler):
            def _send(self, code: int, body: Any) -> None:
                self.send_response(code)
                self.end_headers()
                self.wfile.write(json.dumps(body).encode())

            def do_GET(self):
                if self.path == "/api/tags":
                    self._send(200, {"models": [{"name": m} for m in outer.models]})
                else:
                    self._send(404, {"error": "not found"})

            def do_POST(self):
                payload = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                outer.requests.append((self.path, payload))
                if self.path in outer.override:
                    return self._send(*outer.override[self.path])
                if payload.get("model") not in outer.models:
                    return self._send(404, {"error": f"model '{payload.get('model')}' not found"})
                if self.path == "/api/embed":
                    texts = payload["input"]
                    return self._send(200, {"embeddings": [concept_vector(t) for t in texts]})
                if self.path == "/api/generate":
                    return self._send(200, {"response": fake_answer(payload["prompt"])})
                self._send(404, {"error": "not found"})

            def log_message(self, *a):
                pass

        self._srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.url = f"http://127.0.0.1:{self._srv.server_port}"
        threading.Thread(target=self._srv.serve_forever, daemon=True).start()

    def stop(self) -> None:
        self._srv.shutdown()
        self._srv.server_close()
