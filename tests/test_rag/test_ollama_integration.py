"""Integration tests against a REAL local Ollama server and real models.

They are skipped, with the reason shown by ``pytest -rs``, unless Ollama answers on localhost
and both configured models are already installed. They never download anything: install the
models yourself (``ollama pull nomic-embed-text`` and ``ollama pull llama3.1:8b``) or point the
tests at other installed models with PDF_TOOLKIT_EMBED_MODEL / PDF_TOOLKIT_CHAT_MODEL (and
PDF_TOOLKIT_OLLAMA_URL for a non-default port).

Real models are not perfectly deterministic, but generation uses temperature 0. If a small
chat model fails the abstention or citation assertions, that is a finding about the model,
not a reason to loosen the test: try a larger one.
"""
import sys
import warnings
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))
sys.path.insert(0, str(Path(__file__).parent))
with warnings.catch_warnings():
    warnings.simplefilter("ignore")
    import pymupdf

from pdf_toolkit import cli  # noqa: E402
from pdf_toolkit.exceptions import RAGError  # noqa: E402
from pdf_toolkit.rag import (OllamaClient, OllamaEmbedder, OllamaLLM, RAGIndex,  # noqa: E402
                             build_index)
from pdf_toolkit.rag.ollama import default_chat_model, default_embed_model  # noqa: E402
from rag_fakes import words  # noqa: E402

EMBED, CHAT = default_embed_model(), default_chat_model()


def _skip_reason() -> str | None:
    try:
        installed = OllamaClient(timeout=3).available_models()
    except RAGError as exc:
        return f"Ollama is not reachable ({str(exc).split('.')[0]})"
    names = set(installed) | {n.removesuffix(":latest") for n in installed}
    missing = [m for m in (EMBED, CHAT) if m not in names]
    return f"Ollama model(s) not installed: {', '.join(missing)} (run: ollama pull <name>)" if missing else None


_REASON = _skip_reason()
pytestmark = pytest.mark.skipif(_REASON is not None, reason=_REASON or "")

PAGES = [
    "Employees accrue vacation at a rate of two days per month of service. Unused vacation "
    "carries over to the next calendar year up to a maximum of ten days.",
    "Remote work is permitted up to three days per week with manager approval. Equipment "
    "such as laptops and monitors remains the property of the company.",
    "Expense claims must be submitted within thirty days of purchase together with the "
    "original receipts. Reimbursement is paid with the next monthly payroll.",
]


@pytest.fixture(scope="module")
def pdf(tmp_path_factory) -> Path:
    path = tmp_path_factory.mktemp("ollama-int") / "handbook.pdf"
    doc = pymupdf.open()
    for text in PAGES:
        doc.new_page().insert_textbox(pymupdf.Rect(50, 50, 550, 750), text, fontsize=11)
    doc.save(path)
    return path


@pytest.fixture(scope="module")
def index_dir(pdf, tmp_path_factory) -> Path:
    d = tmp_path_factory.mktemp("ollama-int-idx") / "idx"
    build_index([pdf], d, embedder=OllamaEmbedder(EMBED), backend="numpy")
    return d


def test_real_embeddings_are_semantic_not_lexical(index_dir):
    question = "How much paid leave does a worker gain every four weeks?"   # no content word shared with page 1
    assert words(question).isdisjoint(words(PAGES[0]))
    idx = RAGIndex.load(index_dir)
    hits = idx.retrieve(question, top_k=3)
    assert (hits[0].chunk.source, hits[0].chunk.page) == ("handbook.pdf", 1)
    idx.close()


def test_real_llm_answer_is_grounded_and_cited(index_dir):
    idx = RAGIndex.load(index_dir)
    ans = idx.ask("Can I work from home, and how often?", OllamaLLM(CHAT))
    assert ans.supported, ans.reason
    assert {(c.source, c.page) for c in ans.citations} == {("handbook.pdf", 2)}
    assert "three" in ans.answer.lower() or "3" in ans.answer
    idx.close()


def test_real_unrelated_question_is_declared_unsupported(index_dir):
    idx = RAGIndex.load(index_dir)
    ans = idx.ask("What is the capital city of Australia?", OllamaLLM(CHAT))
    assert not ans.supported and ans.citations == []
    idx.close()


def test_real_cli_index_then_ask(capsys, pdf, tmp_path):
    d = tmp_path / "cli-idx"
    assert cli.main(["rag", "index", str(d), str(pdf), "--store", "numpy"]) == 0
    capsys.readouterr()
    assert cli.main(["rag", "ask", str(d), "When must expense claims be submitted?", "--json"]) == 0
    out = capsys.readouterr().out
    assert '"supported": true' in out and '"page": 3' in out


@pytest.mark.skipif(not __import__("importlib").util.find_spec("chromadb"), reason="chromadb not installed")
def test_real_chroma_index_roundtrip(pdf, tmp_path):
    d = tmp_path / "chroma-idx"
    build_index([pdf], d, embedder=OllamaEmbedder(EMBED), backend="chroma")
    idx = RAGIndex.load(d)
    assert idx.retrieve("reimbursement of costs", 1)[0].chunk.page == 3
    idx.close()
