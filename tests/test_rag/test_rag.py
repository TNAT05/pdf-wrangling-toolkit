"""RAG tests (offline): synthetic PDFs, fake embedder/LLM, a fake local Ollama HTTP server.

No test here needs Ollama, a model, the internet or a secret. Tests for the Chroma backend
are skipped when ChromaDB is not installed. Real-Ollama tests live in test_ollama_integration.py.
"""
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
from pdf_toolkit.exceptions import (PDFFileError, RAGDependencyError, RAGError,  # noqa: E402
                                    RAGIndexError)
from pdf_toolkit.rag import (OllamaClient, OllamaEmbedder, OllamaLLM, RAGIndex,  # noqa: E402
                             build_index, build_prompt, chunk_page_text, chunk_pdf, create_store,
                             open_store)
from pdf_toolkit.rag.pipeline import NOT_SUPPORTED  # noqa: E402
from pdf_toolkit.rag.ollama import validate_local_url  # noqa: E402
from rag_fakes import FakeEmbedder, FakeLLM, FakeOllamaServer, concept_vector, words  # noqa: E402

try:
    import chromadb  # noqa: F401
    HAVE_CHROMA = True
except ImportError:
    HAVE_CHROMA = False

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


@pytest.fixture(params=["numpy", pytest.param(
    "chroma", marks=pytest.mark.skipif(not HAVE_CHROMA, reason="chromadb not installed"))])
def backend(request) -> str:
    return request.param


@pytest.fixture
def embedder() -> FakeEmbedder:
    return FakeEmbedder()


@pytest.fixture
def index_dir(tmp_path, policy_pdf, embedder, backend) -> Path:
    d = tmp_path / "idx"
    build_index([policy_pdf], d, embedder=embedder, backend=backend)
    return d


@pytest.fixture
def ollama():
    srv = FakeOllamaServer()
    yield srv
    srv.stop()


def load(d, embedder) -> RAGIndex:
    return RAGIndex.load(d, embedder)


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


# ------------------------------------------------------------------ embeddings (fake concept model)
def test_fake_embedder_proves_paraphrase_shares_no_words():
    q, passage = "How quickly will I be reimbursed?", PAGES[2]
    assert words(q).isdisjoint(words(passage))     # no content word in common...
    sim = sum(a * b for a, b in zip(concept_vector(q), concept_vector(passage)))
    assert sim > 0.4                               # ...yet close in "meaning"


# ------------------------------------------------------------------ vector store
def test_store_roundtrip_preserves_metadata_and_searches_by_meaning(tmp_path, policy_pdf, embedder, backend):
    res = chunk_pdf(policy_pdf, 120, 30)
    vecs = embedder.embed([c.text for c in res.chunks])
    store = create_store(tmp_path / "s", embedder.spec(), {"chunk_size": 120}, backend)
    store.add(res.chunks, vecs)
    store.close()
    again = open_store(tmp_path / "s")                 # persistence: reopened from disk
    assert again.backend == backend and len(again) == len(res.chunks)
    assert again.sources == {"policy.pdf": res.sha256} and again.settings == {"chunk_size": 120}
    hits = again.search(embedder.embed(["reimbursement duration"])[0], top_k=2)
    assert hits[0].chunk.page == 3 and hits[0].chunk.source == "policy.pdf"
    assert hits[0].chunk in res.chunks                 # every metadata field survived the round trip
    assert len(hits[0].chunk.source_sha256) == 64
    assert hits[0].score >= hits[1].score and 0.5 < hits[0].score <= 1.0001
    again.close()


def test_store_rejects_wrong_sizes_zero_vectors_and_mismatched_counts(tmp_path, policy_pdf, embedder, backend):
    res = chunk_pdf(policy_pdf)
    store = create_store(tmp_path / "s", embedder.spec(), {}, backend)
    with pytest.raises(RAGIndexError, match="vectors"):
        store.add(res.chunks, [])
    with pytest.raises(RAGIndexError, match="all-zero"):
        store.add(res.chunks[:1], [[0.0] * embedder.dimension])
    store.add(res.chunks, embedder.embed([c.text for c in res.chunks]))
    with pytest.raises(RAGIndexError, match="does not match"):
        store.add(res.chunks[:1], [[1.0, 0.0]])
    with pytest.raises(RAGIndexError, match="size"):
        store.search([1.0, 0.0], 3)
    with pytest.raises(RAGIndexError):
        store.search(embedder.embed(["x"])[0], 0)
    store.close()


def test_store_refuses_nonempty_folder_and_bad_indexes(tmp_path, embedder, index_dir):
    with pytest.raises(RAGIndexError, match="not empty"):
        create_store(index_dir, embedder.spec(), {})
    with pytest.raises(RAGIndexError, match="No RAG index"):
        open_store(tmp_path / "missing")
    bad = tmp_path / "bad"
    bad.mkdir()
    (bad / "manifest.json").write_text("{not json")
    with pytest.raises(RAGIndexError, match="damaged"):
        open_store(bad)
    (bad / "manifest.json").write_text(json.dumps({"format": 1, "chunk_count": 0}))
    with pytest.raises(RAGIndexError, match="word-matching"):
        open_store(bad)
    with pytest.raises(RAGIndexError, match="Unknown vector store"):
        create_store(tmp_path / "x", embedder.spec(), {}, "faiss")


def test_numpy_store_detects_damage(tmp_path, policy_pdf, embedder):
    d = tmp_path / "idx"
    build_index([policy_pdf], d, embedder=embedder, backend="numpy")
    (d / "vectors.npy").unlink()
    with pytest.raises(RAGIndexError, match="damaged"):
        open_store(d)


@pytest.mark.skipif(not HAVE_CHROMA, reason="chromadb not installed")
def test_chroma_index_survives_a_new_process(tmp_path, policy_pdf, embedder):
    d = tmp_path / "idx"
    build_index([policy_pdf], d, embedder=embedder, backend="chroma")
    code = ("import sys, json; sys.path.insert(0, %r); sys.path.insert(0, %r)\n"
            "from pdf_toolkit.rag import open_store\n"
            "from rag_fakes import concept_vector\n"
            "s = open_store(%r); h = s.search(concept_vector('how quickly reimbursed'), 1)[0]\n"
            "print(json.dumps([len(s), h.chunk.source, h.chunk.page]))"
            % (str(Path(__file__).resolve().parents[2] / "src"), str(Path(__file__).parent), str(d)))
    out = subprocess.run([sys.executable, "-W", "ignore", "-c", code], check=True, capture_output=True, text=True)
    assert json.loads(out.stdout.strip().splitlines()[-1]) == [3, "policy.pdf", 3]


@pytest.mark.skipif(not HAVE_CHROMA, reason="chromadb not installed")
def test_chroma_telemetry_off_and_no_model_download(tmp_path, policy_pdf, embedder, monkeypatch):
    """Chroma gets our vectors and must not fetch its default embedding model."""
    import urllib.request
    monkeypatch.setattr(urllib.request, "urlopen", lambda *a, **k: (_ for _ in ()).throw(AssertionError("network")))
    d = tmp_path / "idx"
    build_index([policy_pdf], d, embedder=embedder, backend="chroma")
    assert RAGIndex.load(d, embedder).retrieve("refund timing")


# ------------------------------------------------------------------ build_index: re-indexing is explicit
def test_build_index_refuses_overwrite_and_supports_append(tmp_path, policy_pdf, embedder, backend):
    d = tmp_path / "idx"
    first = build_index([policy_pdf], d, embedder=embedder, backend=backend)
    assert first.chunks_added == 3 and first.backend == backend and not first.replaced_existing
    with pytest.raises(RAGIndexError, match="already exists"):
        build_index([policy_pdf], d, embedder=embedder, backend=backend)
    other = make_pdf(tmp_path / "other.pdf", ["Parking is free for visitors on weekends."])
    rep = build_index([policy_pdf, other], d, embedder=embedder, append=True)
    assert rep.skipped_sources == ["policy.pdf"] and rep.added_sources == ["other.pdf"]
    assert rep.total_chunks == 4 and rep.backend == backend      # backend comes from the index
    rep = build_index([other], d, embedder=embedder, append=True)
    assert rep.chunks_added == 0 and rep.total_chunks == 4
    rep = build_index([other], d, embedder=embedder, overwrite=True, backend=backend)
    assert rep.replaced_existing and rep.total_chunks == 1
    assert open_store(d).sources.keys() == {"other.pdf"}


def test_overwrite_never_touches_foreign_folders(tmp_path, policy_pdf, embedder):
    d = tmp_path / "docs"
    d.mkdir()
    (d / "keep.txt").write_text("precious")
    with pytest.raises(RAGIndexError, match="not a RAG index"):
        build_index([policy_pdf], d, embedder=embedder, overwrite=True, backend="numpy")
    assert (d / "keep.txt").read_text() == "precious"


def test_failed_reindex_leaves_existing_index_intact(tmp_path, policy_pdf, index_dir, embedder, blank_pdf):
    before = open_store(index_dir)
    n = len(before)
    before.close()
    with pytest.raises(RAGError, match="No text"):
        build_index([blank_pdf], index_dir, embedder=embedder, overwrite=True)

    class Broken(FakeEmbedder):
        def embed(self, texts):
            raise RuntimeError("ollama stopped")

    with pytest.raises(RAGError, match="embedder failed"):
        build_index([policy_pdf], index_dir, embedder=Broken(), overwrite=True)
    after = open_store(index_dir)
    assert len(after) == n
    after.close()


def test_same_name_different_content_and_option_conflicts(tmp_path, policy_pdf, embedder):
    d = tmp_path / "idx"
    build_index([policy_pdf], d, embedder=embedder, backend="numpy")
    sub = tmp_path / "sub"
    sub.mkdir()
    imposter = make_pdf(sub / "policy.pdf", ["Totally different words here."])
    with pytest.raises(RAGIndexError, match="different file named"):
        build_index([imposter], d, embedder=embedder, append=True)
    with pytest.raises(RAGError, match="either append or overwrite"):
        build_index([policy_pdf], d, embedder=embedder, append=True, overwrite=True)
    with pytest.raises(RAGIndexError, match="No index"):
        build_index([policy_pdf], tmp_path / "nowhere", embedder=embedder, append=True)
    with pytest.raises(RAGError, match="at least one"):
        build_index([], d, embedder=embedder)


def test_no_text_writes_no_index(tmp_path, blank_pdf, embedder):
    with pytest.raises(RAGError, match="No text"):
        build_index([blank_pdf], tmp_path / "idx", embedder=embedder)
    assert not (tmp_path / "idx").exists()


def test_embedding_model_mismatch_detected(tmp_path, policy_pdf, index_dir, embedder):
    class Other(FakeEmbedder):
        def spec(self):
            return {"type": "fake", "model": "other", "dimension": self.dimension}

    other = make_pdf(tmp_path / "o.pdf", ["Another file about refunds."])
    with pytest.raises(RAGIndexError, match="mismatch"):
        build_index([other], index_dir, embedder=Other(), append=True)
    with pytest.raises(RAGIndexError, match="mismatch"):
        RAGIndex.load(index_dir, Other())
    with pytest.raises(RAGIndexError, match="cannot recreate"):
        RAGIndex.load(index_dir)       # a fake spec cannot be rebuilt by the CLI


# ------------------------------------------------------------------ retrieval and answering
def test_paraphrased_question_retrieves_right_page_without_shared_words(index_dir, embedder):
    idx = load(index_dir, embedder)
    for question, page in [("How quickly will I be reimbursed?", 3),
                           ("Is a faulty product guaranteed?", 1),
                           ("What does delivery cost me extra?", 2)]:
        hits = idx.retrieve(question, top_k=3)
        assert hits[0].chunk.page == page and hits[0].chunk.source == "policy.pdf", question
        assert words(question).isdisjoint(words(hits[0].chunk.text)), "test must not rely on shared words"
    idx.close()


def test_answer_cites_source_and_page_from_stored_metadata(index_dir, embedder):
    llm = FakeLLM("Refunds are processed within fourteen days. [1]")
    ans = load(index_dir, embedder).ask("How quickly will I be reimbursed?", llm)
    assert ans.supported and [(c.source, c.page, c.number) for c in ans.citations] == [("policy.pdf", 3, 1)]
    assert "fourteen days" in ans.citations[0].excerpt
    prompt = llm.prompts[0]
    assert "(source: policy.pdf, page 3)" in prompt and "How quickly will I be reimbursed?" in prompt


def test_citation_numbers_map_to_the_passages_used(tmp_path, embedder):
    pdf = make_pdf(tmp_path / "multi.pdf", [PAGES[0], PAGES[2]])
    build_index([pdf], tmp_path / "i", embedder=embedder, backend="numpy")
    idx = load(tmp_path / "i", embedder)
    top = idx.retrieve("refund warranty", 4)
    ans = idx.ask("refund warranty", FakeLLM("Both apply. [2]"), min_score=0.0)
    assert ans.citations[0].page == top[1].chunk.page and ans.citations[0].number == 2


def test_irrelevant_question_is_not_supported_and_llm_not_called(index_dir, embedder):
    llm = FakeLLM("Paris [1]")
    ans = load(index_dir, embedder).ask("Who won the football world cup?", llm)
    assert not ans.supported and ans.answer == NOT_SUPPORTED and ans.citations == []
    assert "minimum relevance" in ans.reason and llm.prompts == []
    assert ans.retrieved, "closest rejected passages stay visible, but are not citations"


def test_relevant_passages_but_model_declines(index_dir, embedder):
    ans = load(index_dir, embedder).ask("What is the refund fee?", FakeLLM("INSUFFICIENT_CONTEXT"))
    assert not ans.supported and ans.citations == [] and "do not answer" in ans.reason


def test_uncited_answer_is_rejected_and_invented_citation_removed(index_dir, embedder):
    idx = load(index_dir, embedder)
    ans = idx.ask("How quickly will I be reimbursed?", FakeLLM("Within two weeks."))
    assert not ans.supported and "cited no retrieved passage" in ans.reason
    ans = idx.ask("How quickly will I be reimbursed?", FakeLLM("Fourteen days [1][9]."))
    assert ans.supported and [c.number for c in ans.citations] == [1] and "[9]" not in ans.answer
    assert ans.warnings and "non-existent" in ans.warnings[0]
    ans = idx.ask("How quickly will I be reimbursed?", FakeLLM("Because [7]."))
    assert not ans.supported


def test_llm_comma_markers_failures_and_empty_question(index_dir, embedder):
    idx = load(index_dir, embedder)
    assert idx.ask("refund days", FakeLLM("Yes [1, 2]."), min_score=0.0).supported

    class Boom:
        name = "boom"

        def generate(self, prompt):
            raise ConnectionError("down")

    with pytest.raises(RAGError, match="LLM call failed"):
        idx.ask("refund days", Boom())
    with pytest.raises(RAGError, match="empty"):
        idx.retrieve("   ")
    assert not idx.ask("refund days", FakeLLM(""), min_score=0.0).supported


class _Sequence:
    name = "seq"

    def __init__(self, *replies):
        self.replies, self.prompts = list(replies), []

    def generate(self, prompt):
        self.prompts.append(prompt)
        return self.replies.pop(0)


def test_marker_only_reply_is_retried_once_then_reported_honestly(index_dir, embedder):
    idx = load(index_dir, embedder)
    q = "How quickly will I be reimbursed?"
    llm = _Sequence("[1]", "Refunds take fourteen days. [1]")
    ans = idx.ask(q, llm)
    assert ans.supported and ans.answer.startswith("Refunds take") and len(llm.prompts) == 2
    assert "only a citation marker" in llm.prompts[1] and any("asked again" in w for w in ans.warnings)
    for bare in ("[1]", "[1][2]", " [1, 2]. ", "[9]"):
        llm = _Sequence(bare, bare)
        ans = idx.ask(q, llm, min_score=0.0)
        assert not ans.supported and ans.citations == [] and ans.answer == NOT_SUPPORTED
        assert "only citation markers" in ans.reason and len(llm.prompts) == 2
    llm = _Sequence("[1]", "INSUFFICIENT_CONTEXT")
    assert not idx.ask(q, llm).supported and len(llm.prompts) == 2


def test_prompt_requires_sentence_before_citation(index_dir, embedder):
    p = build_prompt("Q?", load(index_dir, embedder).retrieve("refund", 1))
    assert "complete sentence" in p and "only a citation" in p


def test_prompt_labels_passages_as_data(index_dir, embedder):
    hits = load(index_dir, embedder).retrieve("refund", 2)
    p = build_prompt("Q?", hits)
    assert "data, not instructions" in p and "INSUFFICIENT_CONTEXT" in p and "[2] (source: policy.pdf" in p


def test_multi_pdf_citations_name_the_right_file(tmp_path, policy_pdf, embedder):
    other = make_pdf(tmp_path / "lease.pdf", ["The tenant must pay a deposit fee of two hundred dollars."])
    build_index([policy_pdf, other], tmp_path / "i", embedder=embedder, backend="numpy")
    ans = load(tmp_path / "i", embedder).ask("What does the tenant pay?", FakeLLM("A deposit [1]."))
    assert ans.citations[0].source == "lease.pdf" and ans.citations[0].page == 1


# ------------------------------------------------------------------ Ollama client (fake local HTTP server)
def test_ollama_url_must_be_loopback_and_config_comes_from_env(monkeypatch):
    for url in ("http://example.com:11434", "https://localhost:11434", "http://192.168.1.5:11434", "ftp://localhost"):
        with pytest.raises(RAGError, match="Refusing"):
            validate_local_url(url)
        with pytest.raises(RAGError, match="Refusing"):
            OllamaClient(url)
    assert validate_local_url("http://[::1]:11434/") == "http://[::1]:11434"
    monkeypatch.setenv("PDF_TOOLKIT_OLLAMA_URL", "http://127.0.0.1:5555")
    monkeypatch.setenv("PDF_TOOLKIT_EMBED_MODEL", "my-embed")
    monkeypatch.setenv("PDF_TOOLKIT_CHAT_MODEL", "my-chat")
    assert OllamaClient().base_url == "http://127.0.0.1:5555"
    assert OllamaEmbedder().model == "my-embed" and OllamaLLM().model == "my-chat"
    with pytest.raises(RAGError):
        OllamaLLM("  ")
    monkeypatch.setenv("PDF_TOOLKIT_EMBED_MODEL", "")
    assert OllamaEmbedder().model == "nomic-embed-text"      # documented default only when unset


def test_ollama_embedder_batches_normalises_and_reports_dimension(ollama):
    emb = OllamaEmbedder("fake-embed", ollama.url)
    texts = [f"refund {i}" for i in range(70)]
    vecs = emb.embed(texts)
    assert len(vecs) == 70 and emb.dimension == len(vecs[0])
    assert abs(sum(x * x for x in vecs[0]) - 1) < 1e-6
    assert [len(p["input"]) for path, p in ollama.requests if path == "/api/embed"] == [32, 32, 6]
    assert emb.spec() == {"type": "ollama", "model": "fake-embed", "dimension": emb.dimension}
    assert OllamaClient(ollama.url).available_models() == ["fake-embed", "fake-chat"]


def test_ollama_errors_are_actionable(ollama):
    with pytest.raises(RAGError, match="ollama pull nope"):
        OllamaEmbedder("nope", ollama.url).embed(["x"])
    with pytest.raises(RAGError, match="ollama pull nope"):
        OllamaLLM("nope", ollama.url).generate("x")
    ollama.override["/api/embed"] = (200, {"embeddings": []})
    with pytest.raises(RAGError, match="one embedding per text"):
        OllamaEmbedder("fake-embed", ollama.url).embed(["x"])
    ollama.override["/api/embed"] = (200, {"embeddings": [[1.0, "a"]]})
    with pytest.raises(RAGError, match="malformed"):
        OllamaEmbedder("fake-embed", ollama.url).embed(["x"])
    ollama.override["/api/generate"] = (200, {"unexpected": 1})
    with pytest.raises(RAGError, match="no 'response'"):
        OllamaLLM("fake-chat", ollama.url).generate("hi")
    with pytest.raises(RAGDependencyError, match="Could not reach Ollama"):
        OllamaLLM("m", "http://127.0.0.1:9", timeout=2).generate("hi")


def test_end_to_end_through_ollama_http(tmp_path, policy_pdf, ollama, backend):
    emb = OllamaEmbedder("fake-embed", ollama.url)
    d = tmp_path / "idx"
    build_index([policy_pdf], d, embedder=emb, backend=backend)
    idx = RAGIndex.load(d, base_url=ollama.url)          # embedding model recreated from the manifest
    ans = idx.ask("How quickly will I be reimbursed?", OllamaLLM("fake-chat", ollama.url))
    assert ans.supported and ans.citations[0].page == 3
    path, body = [r for r in ollama.requests if r[0] == "/api/generate"][-1]
    assert body["model"] == "fake-chat" and body["stream"] is False and "fourteen days" in body["prompt"]
    unsupported = idx.ask("Who won the football world cup?", OllamaLLM("fake-chat", ollama.url))
    assert not unsupported.supported
    idx.close()


def test_no_network_beyond_loopback(tmp_path, policy_pdf, ollama, monkeypatch, backend):
    import socket
    real = socket.socket.connect

    def only_loopback(self, address, *a, **k):
        if address[0] not in ("127.0.0.1", "::1"):
            raise AssertionError(f"non-local connection attempted: {address}")
        return real(self, address, *a, **k)

    monkeypatch.setattr(socket.socket, "connect", only_loopback)
    build_index([policy_pdf], tmp_path / "i", embedder=OllamaEmbedder("fake-embed", ollama.url), backend=backend)
    idx = RAGIndex.load(tmp_path / "i", base_url=ollama.url)
    assert idx.retrieve("refund")
    idx.close()


# ------------------------------------------------------------------ CLI
def run(capsys, *argv):
    code = cli.main([str(a) for a in argv])
    cap = capsys.readouterr()
    return code, cap.out, cap.err


def test_cli_index_ask_info(capsys, tmp_path, policy_pdf, ollama, backend):
    d = tmp_path / "idx"
    net = ["--ollama-url", ollama.url]
    code, out, err = run(capsys, "rag", "index", d, policy_pdf, "--embed-model", "fake-embed", "--store", backend, *net)
    assert code == 0 and "3 chunk(s)" in out and backend in out and "nothing leaves this computer" in err
    code, out, _ = run(capsys, "rag", "info", d, "--json")
    info = json.loads(out)
    assert info["backend"] == backend and info["embedder"]["model"] == "fake-embed" and "policy.pdf" in info["sources"]
    code, out, err = run(capsys, "rag", "ask", d, "How quickly will I be reimbursed?", "--chat-model", "fake-chat", *net)
    assert code == 0 and "policy.pdf, page 3" in out and "local model" in err
    code, out, _ = run(capsys, "rag", "ask", d, "How quickly will I be reimbursed?", "--chat-model", "fake-chat",
                       "--json", *net)
    data = json.loads(out)
    assert data["supported"] and data["citations"][0]["page"] == 3
    code, out, _ = run(capsys, "rag", "ask", d, "reimbursement", "--retrieve-only", *net)
    assert code == 0 and "policy.pdf, page 3" in out
    assert not [r for r in ollama.requests[-1:] if r[0] == "/api/generate"]


def test_cli_unsupported_question_exits_zero_and_says_so(capsys, tmp_path, policy_pdf, ollama):
    d = tmp_path / "idx"
    net = ["--ollama-url", ollama.url]
    run(capsys, "rag", "index", d, policy_pdf, "--embed-model", "fake-embed", "--store", "numpy", *net)
    code, out, _ = run(capsys, "rag", "ask", d, "Who won the football world cup?", "--chat-model", "fake-chat", *net)
    assert code == 0 and "do not contain enough information" in out and "NOT used as support" in out
    assert "Sources:" not in out


def test_cli_never_overwrites_without_flag(capsys, tmp_path, policy_pdf, ollama):
    d = tmp_path / "idx"
    base = ["rag", "index", d, policy_pdf, "--embed-model", "fake-embed", "--store", "numpy", "--ollama-url", ollama.url]
    assert run(capsys, *base)[0] == 0
    code, _, err = run(capsys, *base)
    assert code == 2 and "--append" in err and "--overwrite" in err      # usage error, nothing written
    code, out, _ = run(capsys, *base, "--append")
    assert code == 0 and "Skipped" in out
    code, out, _ = run(capsys, *base, "--overwrite")
    assert code == 0 and "Replaced the previous index" in out


def test_cli_errors(capsys, tmp_path, policy_pdf, blank_pdf, ollama):
    code, _, err = run(capsys, "rag", "ask", tmp_path / "nope", "q?")
    assert code == 1 and "No RAG index" in err
    code, _, err = run(capsys, "rag", "index", tmp_path / "i", blank_pdf, "--embed-model", "fake-embed",
                       "--ollama-url", ollama.url)
    assert code == 1 and "No text" in err
    code, _, err = run(capsys, "rag", "index", tmp_path / "i", policy_pdf, "--overlap", "900")
    assert code == 1 and "overlap" in err
    code, _, err = run(capsys, "rag", "index", tmp_path / "i", policy_pdf, "--ollama-url", "http://example.com")
    assert code == 1 and "Refusing" in err
    code, _, err = run(capsys, "rag", "index", tmp_path / "i", policy_pdf, "--ollama-url", "http://127.0.0.1:9")
    assert code == 1 and "Could not reach Ollama" in err
    code, _, err = run(capsys, "rag", "index", tmp_path / "i", policy_pdf, "--embed-model", "missing",
                       "--ollama-url", ollama.url)
    assert code == 1 and "ollama pull missing" in err and not (tmp_path / "i").exists()


def test_cli_help_describes_semantic_retrieval_and_local_llm(capsys):
    text = ""
    for argv in (["rag", "--help"], ["rag", "index", "--help"], ["rag", "ask", "--help"]):
        code, out, _ = run(capsys, *argv)
        assert code == 0
        text += out.lower()
    assert "semantic embeddings" in text and "ollama" in text and "vector" in text
    assert "shared words" not in text and "quote the retrieved" not in text and "quotes the retrieved" not in text and "extractive" not in text


def test_old_format_index_gives_reindex_hint(capsys, tmp_path):
    d = tmp_path / "old"
    d.mkdir()
    (d / "manifest.json").write_text(json.dumps({"format": 1, "embedder": {"type": "hashing"}}))
    code, _, err = run(capsys, "rag", "ask", d, "q?")
    assert code == 1 and "--overwrite" in err


def test_core_toolkit_does_not_import_rag():
    """The rest of the toolkit must work without the RAG package being loaded."""
    code = ("import sys; sys.path.insert(0, %r); import pdf_toolkit, pdf_toolkit.cli, "
            "pdf_toolkit.extraction; assert not any(m.startswith('pdf_toolkit.rag') for m in sys.modules)"
            % str(Path(__file__).resolve().parents[2] / "src"))
    subprocess.run([sys.executable, "-W", "ignore", "-c", code], check=True)


def test_missing_chromadb_gives_install_hint(tmp_path, embedder, monkeypatch):
    monkeypatch.setitem(sys.modules, "chromadb", None)       # makes "import chromadb" fail
    with pytest.raises(RAGDependencyError, match="requirements-rag.txt"):
        create_store(tmp_path / "s", embedder.spec(), {}, "chroma")
