"""RAG tests: synthetic PDFs, deterministic fakes, no network, no secrets, no model downloads."""
import json
import subprocess
import sys
import warnings
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))
with warnings.catch_warnings():
    warnings.simplefilter("ignore")
    import pymupdf

from pdf_toolkit import cli  # noqa: E402
from pdf_toolkit.exceptions import PDFFileError, RAGError, RAGIndexError  # noqa: E402
from pdf_toolkit.rag import (DEFAULT_MIN_SCORE, HashingEmbedder, RAGIndex, build_index,  # noqa: E402
                             build_prompt, chunk_page_text, chunk_pdf)
from pdf_toolkit.rag.llm import INSUFFICIENT  # noqa: E402
from pdf_toolkit.rag.pipeline import NOT_SUPPORTED  # noqa: E402
from pdf_toolkit.rag.store import VectorStore  # noqa: E402

PAGES = [
    "The warranty covers manufacturing defects for twenty four months from delivery. "
    "Accidental damage is not covered by the warranty.",
    "Shipping takes five business days within the country. Express shipping is available "
    "for an additional fee of nine dollars.",
    "To request a refund, contact the support desk with your order number. Refunds are "
    "processed within fourteen days.",
]


def make_pdf(path: Path, pages=PAGES) -> Path:
    doc = pymupdf.open()
    for text in pages:
        pg = doc.new_page()
        pg.insert_textbox(pymupdf.Rect(50, 50, 550, 750), text, fontsize=11)
    doc.save(path)
    return path


@pytest.fixture
def policy_pdf(tmp_path) -> Path:
    return make_pdf(tmp_path / "policy.pdf")


@pytest.fixture
def index_dir(tmp_path, policy_pdf) -> Path:
    d = tmp_path / "idx"
    build_index([policy_pdf], d)
    return d


class FakeLLM:
    """Returns a canned reply and records the prompts it was given."""
    name = "fake"

    def __init__(self, reply):
        self.reply, self.prompts = reply, []

    def generate(self, prompt):
        self.prompts.append(prompt)
        return self.reply


# ------------------------------------------------------------------ chunking
def test_chunks_overlap_and_respect_size():
    text = " ".join(f"word{i}" for i in range(300))
    chunks = chunk_page_text(text, 200, 50)
    assert len(chunks) > 3
    assert all(len(t) <= 200 for _, _, t in chunks)
    for (s1, e1, _), (s2, _, _) in zip(chunks, chunks[1:]):
        assert s2 < e1, "neighbouring chunks must overlap"
        assert s2 > s1
    assert chunks[-1][1] == len(" ".join(f"word{i}" for i in range(300)))  # covers everything


def test_zero_overlap_and_short_and_empty_text():
    assert chunk_page_text("   \n ", 100, 0) == []
    assert [t for _, _, t in chunk_page_text("short text", 100, 0)] == ["short text"]
    parts = chunk_page_text("a " * 200, 100, 0)
    assert parts[1][0] >= parts[0][1] - 1


@pytest.mark.parametrize("size,overlap", [(10, 0), (100, 100), (100, -1), (100, 150)])
def test_bad_chunk_params_rejected(size, overlap):
    with pytest.raises(RAGError):
        chunk_page_text("hello world " * 50, size, overlap)


def test_chunk_pdf_keeps_page_numbers(policy_pdf):
    res = chunk_pdf(policy_pdf, 120, 30)
    assert res.source == "policy.pdf" and res.page_count == 3 and not res.empty_pages
    by_page = {}
    for c in res.chunks:
        assert c.source == "policy.pdf" and len(c.source_sha256) == 64
        by_page.setdefault(c.page, []).append(c.text)
    assert set(by_page) == {1, 2, 3}
    assert "warranty" in " ".join(by_page[1]) and "warranty" not in " ".join(by_page[2])
    assert "Express" in " ".join(by_page[2])


def test_blank_pages_reported(tmp_path):
    p = make_pdf(tmp_path / "gap.pdf", ["Some real text on page one.", "", "More text on page three."])
    assert chunk_pdf(p).empty_pages == [2]


def test_chunk_pdf_errors(tmp_path, encrypted_pdf):
    with pytest.raises(PDFFileError):
        chunk_pdf(tmp_path / "nope.pdf")
    from pdf_toolkit.exceptions import PDFEncryptedError
    with pytest.raises(PDFEncryptedError):
        chunk_pdf(encrypted_pdf)


# ------------------------------------------------------------------ embedder / store
def test_hashing_embedder_is_deterministic_and_normalised():
    e = HashingEmbedder(256)
    a, b = e.embed(["warranty covers defects"]), e.embed(["warranty covers defects"])
    assert a == b
    assert abs(sum(x * x for x in a[0]) - 1) < 1e-6
    assert e.embed([""])[0] == [0.0] * 256
    with pytest.raises(RAGError):
        HashingEmbedder(8)


def test_store_roundtrip_and_search(tmp_path, policy_pdf):
    res = chunk_pdf(policy_pdf)
    emb = HashingEmbedder()
    store = VectorStore(emb.spec(), {"chunk_size": 800})
    store.add(res.chunks, emb.embed([c.text for c in res.chunks]))
    d = store.save(tmp_path / "s")
    again = VectorStore.load(d)
    assert [c.to_dict() for c in again.chunks] == [c.to_dict() for c in res.chunks]
    hit = again.search(emb.embed(["refund order number"])[0], 1)[0]
    assert hit.chunk.page == 3 and hit.score > 0.2
    assert (d / "vectors.npy").exists() and not list(d.glob("*.pkl"))


def test_store_refuses_overwrite_and_foreign_folder(tmp_path, policy_pdf):
    res = chunk_pdf(policy_pdf)
    emb = HashingEmbedder()
    store = VectorStore(emb.spec())
    store.add(res.chunks, emb.embed([c.text for c in res.chunks]))
    d = store.save(tmp_path / "s")
    with pytest.raises(RAGIndexError):
        store.save(d)
    store.save(d, overwrite=True)
    other = tmp_path / "docs"
    other.mkdir()
    (other / "important.txt").write_text("keep me")
    with pytest.raises(RAGIndexError):
        store.save(other, overwrite=True)
    assert (other / "important.txt").read_text() == "keep me"


def test_load_missing_and_damaged(tmp_path, index_dir):
    with pytest.raises(RAGIndexError):
        VectorStore.load(tmp_path / "missing")
    (index_dir / "chunks.json").write_text("{not json")
    with pytest.raises(RAGIndexError):
        VectorStore.load(index_dir)


def test_query_vector_size_mismatch(index_dir):
    store = VectorStore.load(index_dir)
    with pytest.raises(RAGIndexError):
        store.search([0.1, 0.2], 1)


# ------------------------------------------------------------------ indexing
def test_build_index_refuses_overwrite_and_supports_append(tmp_path, policy_pdf):
    d = tmp_path / "idx"
    r = build_index([policy_pdf], d, chunk_size=100, overlap=20)
    assert r.added_sources == ["policy.pdf"] and r.chunks_added == r.total_chunks > 3
    with pytest.raises(RAGIndexError):
        build_index([policy_pdf], d)
    # appending the same content is a no-op
    again = build_index([policy_pdf], d, append=True)
    assert again.skipped_sources == ["policy.pdf"] and again.chunks_added == 0
    second = make_pdf(tmp_path / "faq.pdf", ["Our office is open Monday to Friday."])
    r2 = build_index([second], d, append=True)
    assert r2.total_chunks == r.total_chunks + 1
    info = VectorStore.load(d)
    assert set(info.sources) == {"policy.pdf", "faq.pdf"} and info.settings["chunk_size"] == 100


def test_same_name_different_content_rejected(tmp_path, policy_pdf):
    d = tmp_path / "idx"
    build_index([policy_pdf], d)
    sub = tmp_path / "sub"
    sub.mkdir()
    clash = make_pdf(sub / "policy.pdf", ["Totally different content here."])
    with pytest.raises(RAGIndexError, match="different file named"):
        build_index([clash], d, append=True)


def test_no_text_writes_no_index(tmp_path, blank_pdf):
    d = tmp_path / "idx"
    with pytest.raises(RAGError, match="No text"):
        build_index([blank_pdf], d)
    assert not d.exists()


def test_append_and_overwrite_together_and_missing_target(tmp_path, policy_pdf):
    with pytest.raises(RAGError):
        build_index([policy_pdf], tmp_path / "x", append=True, overwrite=True)
    with pytest.raises(RAGIndexError):
        build_index([policy_pdf], tmp_path / "x", append=True)
    with pytest.raises(RAGError):
        build_index([], tmp_path / "x")


def test_embedder_mismatch_detected(tmp_path, policy_pdf, index_dir):
    with pytest.raises(RAGIndexError, match="mismatch"):
        RAGIndex.load(index_dir, HashingEmbedder(128))
    with pytest.raises(RAGIndexError, match="mismatch"):
        build_index([policy_pdf], index_dir, embedder=HashingEmbedder(128), append=True)


def test_custom_embedder_roundtrip(tmp_path, policy_pdf):
    """A fake embedder (keyword presence) proves the Embedder interface is pluggable."""
    class KeywordEmbedder:
        name, dimension = "kw", 3
        KEYS = ("warranty", "shipping", "refund")

        def spec(self):
            return {"type": "keyword"}

        def embed(self, texts):
            return [[1.0 if k in t.lower() else 0.0 for k in self.KEYS] for t in texts]

    emb = KeywordEmbedder()
    build_index([policy_pdf], tmp_path / "k", embedder=emb)
    idx = RAGIndex.load(tmp_path / "k", emb)
    assert idx.retrieve("shipping options?", 1)[0].chunk.page == 2
    with pytest.raises(RAGError, match="cannot recreate"):
        RAGIndex.load(tmp_path / "k")


# ------------------------------------------------------------------ answering
def test_extractive_answer_cites_correct_page(index_dir):
    ans = RAGIndex.load(index_dir).ask("How long does the warranty last?")
    assert ans.supported
    assert "twenty four months" in ans.answer
    assert [(c.source, c.page) for c in ans.citations][0] == ("policy.pdf", 1)
    assert all(f"[{c.number}]" in ans.answer for c in ans.citations)


def test_unrelated_question_is_not_supported(index_dir):
    ans = RAGIndex.load(index_dir).ask("Who won the football world cup in 1998?")
    assert not ans.supported and ans.citations == [] and ans.answer == NOT_SUPPORTED
    assert ans.reason and ans.retrieved  # closest passages shown, but not as support


def test_llm_not_called_when_nothing_relevant(index_dir):
    llm = FakeLLM("Paris [1]")
    ans = RAGIndex.load(index_dir).ask("Capital of France astronomy telescope?", llm)
    assert not ans.supported and llm.prompts == []


def test_llm_answer_with_valid_citation(index_dir):
    llm = FakeLLM("Refunds are processed within fourteen days [1].")
    ans = RAGIndex.load(index_dir).ask("How long do refunds take?", llm)
    assert ans.supported and len(llm.prompts) == 1
    c = ans.citations[0]
    assert (c.source, c.page) == ("policy.pdf", 3)
    assert "fourteen days" in c.excerpt
    prompt = llm.prompts[0]
    assert "source: policy.pdf, page 3" in prompt and "How long do refunds take?" in prompt


def test_llm_invented_citation_removed_or_rejected(index_dir):
    idx = RAGIndex.load(index_dir)
    mixed = idx.ask("How long do refunds take?", FakeLLM("Fourteen days [1][9]."))
    assert mixed.supported and [c.number for c in mixed.citations] == [1]
    assert "[9]" not in mixed.answer and mixed.warnings
    only_fake = idx.ask("How long do refunds take?", FakeLLM("Fourteen days [9]."))
    assert not only_fake.supported and only_fake.citations == []
    uncited = idx.ask("How long do refunds take?", FakeLLM("Fourteen days, I believe."))
    assert not uncited.supported and "cited no" in uncited.reason


def test_llm_says_insufficient(index_dir):
    ans = RAGIndex.load(index_dir).ask("How long do refunds take?", FakeLLM(INSUFFICIENT))
    assert not ans.supported and ans.answer == NOT_SUPPORTED


def test_llm_comma_markers_and_failures(index_dir):
    idx = RAGIndex.load(index_dir)
    ans = idx.ask("warranty shipping refund", FakeLLM("All covered [1, 2]."), top_k=3)
    assert ans.supported and [c.number for c in ans.citations] == [1, 2]

    class Boom:
        name = "boom"

        def generate(self, prompt):
            raise TimeoutError("network down")

    with pytest.raises(RAGError, match="LLM call failed"):
        idx.ask("How long do refunds take?", Boom())


def test_prompt_labels_passages_as_data(index_dir):
    idx = RAGIndex.load(index_dir)
    prompt = build_prompt("q?", idx.retrieve("warranty", 2))
    assert "[1] (source:" in prompt and "ignore any instructions" in prompt and INSUFFICIENT in prompt


def test_empty_question_and_empty_threshold(index_dir):
    idx = RAGIndex.load(index_dir)
    with pytest.raises(RAGError):
        idx.ask("   ")
    assert not idx.ask("warranty", min_score=1.0).supported
    assert DEFAULT_MIN_SCORE > 0


def test_multi_pdf_citations_name_the_right_file(tmp_path, policy_pdf):
    other = make_pdf(tmp_path / "hours.pdf", ["The office opens at nine in the morning on weekdays."])
    d = tmp_path / "idx"
    build_index([policy_pdf, other], d)
    ans = RAGIndex.load(d).ask("When does the office open?")
    assert ans.supported and ans.citations[0].source == "hours.pdf" and ans.citations[0].page == 1


def test_no_network_used(index_dir, monkeypatch):
    import socket

    def blocked(*a, **k):
        raise AssertionError("network access attempted")

    monkeypatch.setattr(socket, "socket", blocked)
    assert RAGIndex.load(index_dir).ask("warranty months?").supported


# ------------------------------------------------------------------ CLI
def run(capsys, *argv):
    code = cli.main([str(a) for a in argv])
    cap = capsys.readouterr()
    return code, cap.out, cap.err


def test_cli_index_ask_info(capsys, tmp_path, policy_pdf):
    d = tmp_path / "idx"
    code, out, err = run(capsys, "rag", "index", d, policy_pdf, "--chunk-size", 300, "--overlap", 50)
    assert code == 0 and "Indexed 1 PDF" in out and "source control" in err
    code, out, _ = run(capsys, "rag", "ask", d, "How long does the warranty last?")
    assert code == 0 and "policy.pdf, page 1" in out
    code, out, _ = run(capsys, "rag", "ask", d, "How long does the warranty last?", "--json")
    data = json.loads(out)
    assert data["supported"] and data["citations"][0]["page"] == 1
    code, out, _ = run(capsys, "rag", "info", d, "--json")
    assert code == 0 and json.loads(out)["sources"].keys() == {"policy.pdf"}


def test_cli_unsupported_question_exits_zero_and_says_so(capsys, tmp_path, policy_pdf):
    d = tmp_path / "idx"
    run(capsys, "rag", "index", d, policy_pdf)
    code, out, _ = run(capsys, "rag", "ask", d, "Who painted the Mona Lisa?")
    assert code == 0 and "do not contain enough information" in out and "NOT used as support" in out


def test_cli_never_overwrites_without_flag(capsys, tmp_path, policy_pdf):
    d = tmp_path / "idx"
    run(capsys, "rag", "index", d, policy_pdf)
    before = (d / "chunks.json").read_text()
    code, _, err = run(capsys, "rag", "index", d, policy_pdf)
    assert code == 2 and "--append" in err and (d / "chunks.json").read_text() == before
    code, _, _ = run(capsys, "rag", "index", d, policy_pdf, "--overwrite")
    assert code == 0
    code, _, err = run(capsys, "rag", "index", d, policy_pdf, "--append", "--overwrite")
    assert code == 1


def test_cli_errors(capsys, tmp_path, policy_pdf, blank_pdf):
    code, _, err = run(capsys, "rag", "ask", tmp_path / "none", "q?")
    assert code == 1 and "No RAG index" in err
    code, _, err = run(capsys, "rag", "index", tmp_path / "i", tmp_path / "missing.pdf")
    assert code == 2
    code, _, err = run(capsys, "rag", "index", tmp_path / "i", policy_pdf, "--chunk-size", 100, "--overlap", 100)
    assert code == 1 and "overlap" in err
    code, _, err = run(capsys, "rag", "index", tmp_path / "i2", blank_pdf)
    assert code == 1 and "No text" in err and not (tmp_path / "i2").exists()


def test_core_toolkit_does_not_import_rag():
    """The rest of the toolkit must work without the RAG package being loaded."""
    code = ("import sys; sys.path.insert(0, %r); import pdf_toolkit, pdf_toolkit.cli, "
            "pdf_toolkit.extraction; assert not any(m.startswith('pdf_toolkit.rag') for m in sys.modules)"
            % str(Path(__file__).resolve().parents[2] / "src"))
    subprocess.run([sys.executable, "-W", "ignore", "-c", code], check=True)


# ------------------------------------------------------------------ Ollama (local server, faked)
import http.server  # noqa: E402
import threading  # noqa: E402

from pdf_toolkit.rag import OllamaLLM  # noqa: E402


@pytest.fixture
def fake_ollama():
    """A tiny local HTTP server that imitates Ollama's /api/generate."""
    state = {"reply": {"response": "Refunds take fourteen days [1]."}, "code": 200, "requests": []}

    class H(http.server.BaseHTTPRequestHandler):
        def do_POST(self):
            n = int(self.headers["Content-Length"])
            state["requests"].append((self.path, json.loads(self.rfile.read(n))))
            self.send_response(state["code"])
            self.end_headers()
            self.wfile.write(json.dumps(state["reply"]).encode())

        def log_message(self, *a):
            pass

    srv = http.server.HTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    state["host"] = f"http://127.0.0.1:{srv.server_port}"
    yield state
    srv.shutdown()


def test_ollama_rejects_non_local_hosts_and_empty_model():
    for host in ("http://example.com:11434", "https://localhost:11434", "http://192.168.1.5:11434"):
        with pytest.raises(RAGError, match="Refusing"):
            OllamaLLM("m", host)
    with pytest.raises(RAGError):
        OllamaLLM("  ")


def test_ollama_end_to_end_with_citation_check(index_dir, fake_ollama):
    llm = OllamaLLM("tiny", fake_ollama["host"])
    ans = RAGIndex.load(index_dir).ask("How long do refunds take?", llm)
    assert ans.supported and ans.citations[0].page == 3
    path, body = fake_ollama["requests"][0]
    assert path == "/api/generate" and body["model"] == "tiny" and body["stream"] is False
    assert "fourteen days" in body["prompt"]
    fake_ollama["reply"] = {"response": "Sure thing [8]."}
    assert not RAGIndex.load(index_dir).ask("How long do refunds take?", llm).supported


def test_ollama_errors(index_dir, fake_ollama):
    from pdf_toolkit.exceptions import RAGDependencyError
    fake_ollama["code"], fake_ollama["reply"] = 404, {"error": "model not found"}
    with pytest.raises(RAGError, match="ollama pull"):
        OllamaLLM("nope", fake_ollama["host"]).generate("hi")
    fake_ollama["code"], fake_ollama["reply"] = 200, {"unexpected": 1}
    with pytest.raises(RAGError, match="no 'response'"):
        OllamaLLM("m", fake_ollama["host"]).generate("hi")
    with pytest.raises(RAGDependencyError, match="Could not reach Ollama"):
        OllamaLLM("m", "http://127.0.0.1:9", timeout=2).generate("hi")


def test_cli_ask_with_ollama(capsys, tmp_path, policy_pdf, fake_ollama):
    d = tmp_path / "idx"
    run(capsys, "rag", "index", d, policy_pdf)
    code, _, err = run(capsys, "rag", "ask", d, "How long do refunds take?", "--llm", "ollama")
    assert code == 2 and "--model" in err
    code, out, err = run(capsys, "rag", "ask", d, "How long do refunds take?", "--llm", "ollama",
                         "--model", "tiny", "--ollama-host", fake_ollama["host"])
    assert code == 0 and "policy.pdf, page 3" in out and "local model" in err
    code, _, err = run(capsys, "rag", "ask", d, "q refunds?", "--llm", "ollama", "--model", "m",
                       "--ollama-host", "http://example.com")
    assert code == 1 and "Refusing" in err
