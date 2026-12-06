# RAG guide: ask questions about your PDFs with a local model (optional)

RAG (retrieval-augmented generation) means: find the passages of your PDFs that are closest in *meaning* to a question, hand only those passages to a language model, and answer **only** from them, citing the PDF and page. This feature is optional. The rest of the toolkit never imports it. Everything runs on your own computer.

## How it works

| Step | What happens | Where |
|---|---|---|
| 1. Extract | Text is read page by page (`extraction.extract_text_per_page`, PyMuPDF). Each piece of text remembers its **file name** and **page number**. | `rag/chunking.py` |
| 2. Chunk | Each page is cut into overlapping windows: `--chunk-size` characters (default 800) sharing `--overlap` characters (default 150), preferring to cut at spaces. A chunk never crosses a page break, so its page number is exact. | `rag/chunking.py` |
| 3. Embed | Every chunk is turned into a vector by a **local Ollama embedding model** (default `nomic-embed-text`). Passages with similar meaning get nearby vectors even when they share no words ("reimbursed" finds "refund"). | `rag/ollama.py` |
| 4. Store | Vectors, chunk text and metadata (`source`, `page`, position, file SHA-256) are saved in a **persistent local vector database** (ChromaDB, cosine similarity) inside the index folder. | `rag/store.py` |
| 5. Retrieve | The question is embedded with the same model and the `--top-k` (default 4) nearest chunks are fetched. Chunks scoring below `--min-score` (default 0.30) are dropped. | `rag/pipeline.py` |
| 6. Generate | The question and the surviving passages, numbered `[1]`, `[2]`... with their source and page, go to a **local Ollama chat model** (default `llama3.1:8b`, about 5 GB) with rules: use only the passages, cite their numbers, reply `INSUFFICIENT_CONTEXT` if they do not contain the answer. | `rag/llm.py`, `rag/ollama.py` |
| 7. Cite and check | Citations are built from the stored metadata for the passage numbers the reply actually used. The model's own text is never trusted for citations (see below). | `rag/pipeline.py` |

The older word-matching embedder and the quote-the-passages answerer were **removed**. There is no mode that matches on shared words or fakes an answer without a model: if Ollama is not running, the commands stop and tell you why. Indexes built by that older version cannot be reused; rebuild them with `rag index ... --overwrite`.

## Install and set up

1. **Python packages** (the vector database is the only addition):

   ```bash
   python -m pip install -r requirements.txt
   python -m pip install -r requirements-rag.txt      # NumPy + ChromaDB
   ```

2. **Ollama** is a separate program (not a pip package). Install it from <https://ollama.com/download> (Windows, macOS, Linux). On Windows and macOS it runs in the background after installing; on Linux start it with `ollama serve`. Check with `ollama --version` and open <http://localhost:11434> (it answers "Ollama is running").

3. **Pull the models once** (downloads of roughly 0.3 GB and 2 GB; the toolkit never downloads models for you):

   ```bash
   ollama pull nomic-embed-text      # embeddings
   ollama pull llama3.1:8b           # answers, about 5 GB (any chat model you prefer works)
   ollama list                       # confirm both are installed
   ```

4. **Configure** (optional; the values above are only defaults). Command-line options win over environment variables:

   | Setting | Option | Environment variable | Default |
   |---|---|---|---|
   | Ollama address | `--ollama-url` | `PDF_TOOLKIT_OLLAMA_URL` | `http://localhost:11434` |
   | Embedding model | `--embed-model` | `PDF_TOOLKIT_EMBED_MODEL` | `nomic-embed-text` |
   | Chat model | `--chat-model` | `PDF_TOOLKIT_CHAT_MODEL` | `llama3.1:8b` |

   ```bash
   # PowerShell                                    # bash
   $env:PDF_TOOLKIT_CHAT_MODEL = "qwen2.5:3b"      export PDF_TOOLKIT_CHAT_MODEL=qwen2.5:3b
   ```

   The index remembers which embedding model built it, so `rag ask` uses that model automatically.

## Index a PDF, then ask a question

```bash
python -m pdf_toolkit rag index my-index contract.pdf handbook.pdf
python -m pdf_toolkit rag ask my-index "How long do I have to give notice?"
python -m pdf_toolkit rag info my-index
```

Example output (the answer text comes from your model):

```
The notice period is thirty days. [1]

Sources:
  [1] contract.pdf, page 4 (score 0.71): The notice period is thirty days ...
```

Useful options: `rag ask --retrieve-only` shows the retrieved passages and scores without calling the chat model (handy for checking retrieval and tuning `--min-score`); `--json` gives machine-readable output; `--top-k`, `--min-score`, `--timeout`; `rag index --chunk-size/--overlap`, `--password-env`/`--ask-password` for encrypted PDFs.

## Re-indexing is explicit

`rag index` never replaces or changes anything on its own:

* **New folder** (or an empty one): the index is created.
* **Existing index folder** and no flag: the command stops with an error.
* `--append`: adds PDFs to the existing index. Files with identical content are skipped; a *different* file with an already-used name is refused so citations stay unambiguous. The embedding model must match the index (otherwise vectors would be incomparable), and the index's own chunk settings and store are kept.
* `--overwrite`: replaces the index. Only a folder that already holds an index (has `manifest.json`) is ever replaced; any other folder is refused untouched. All extraction and embedding finishes **before** the old index is deleted, so if Ollama stops or a PDF has no text, the old index survives.
* `--append` and `--overwrite` cannot be combined. Nothing is written if no PDF yields text.
* Changed a PDF? Re-index it: a file's content hash is stored, but there is no per-file delete, so use `--overwrite` with all your PDFs.

## Citations, and when the documents do not support an answer

Every chunk carries `source` (file name) and `page` from extraction through embedding, storage (as Chroma metadata), retrieval and the prompt (`[1] (source: contract.pdf, page 4)`). A citation shown to you is built from that stored metadata for a passage the answer used. The model's reply is treated as untrusted text:

* Markers like `[9]` for a passage that was not provided are removed, with a warning.
* A reply that cites **no** valid passage is rejected as unsupported, however confident it sounds.

A question is declared **unsupported** (message: *The indexed documents do not contain enough information to answer this question.*, plus the reason, exit code 0) when:

1. no retrieved passage reaches `--min-score`; the chat model is **not called** at all;
2. the model replies `INSUFFICIENT_CONTEXT` or nothing;
3. the model's reply has no valid citation.

In those cases no citations are shown; the closest passages are listed only as "closest, NOT used as support".

## Vector database choice

**ChromaDB** is used because it is a local, embedded vector database with persistence in a plain folder, cosine search and per-chunk metadata, installed with `pip` and needing no server. It is added **only** to `requirements-rag.txt`. It is a large install (it pulls in `onnxruntime` and other packages). The toolkit turns Chroma's anonymous telemetry off and always passes its own vectors, so Chroma does not download or run an embedding model of its own. For small collections `rag index --store numpy` uses a built-in NumPy store (exact search, no ChromaDB). The same pipeline and tests cover both stores; the choice is recorded in the index.

## Using Python

```python
from pdf_toolkit.rag import OllamaEmbedder, OllamaLLM, RAGIndex, build_index
build_index(["contract.pdf"], "my-index", embedder=OllamaEmbedder("nomic-embed-text"),
            chunk_size=600, overlap=100)
index = RAGIndex.load("my-index")                       # embedder recreated from the index
answer = index.ask("What is the notice period?", OllamaLLM("llama3.1:8b"))
print(answer.supported, answer.answer, [(c.source, c.page) for c in answer.citations])
index.close()
```

Another embedder or LLM only needs `embed(texts)`, `spec()`, `name`, `dimension` and `generate(prompt)`, `name`. The offline tests use fakes of both.

## Privacy and data flow

* Text extraction, embedding, storage, search and answering all happen on your computer. The only network traffic is HTTP to Ollama on **localhost**; any other address is refused (`--ollama-url http://example.com` fails), so document text and questions cannot be sent elsewhere by mistake. No external LLM or embedding API, no key, no telemetry, no cloud storage.
* Ollama itself downloads models when *you* run `ollama pull`; that is outside this toolkit.
* The index folder **contains the text of your documents**. Treat it like the PDFs: do not commit it (the `.gitignore` covers `.rag/`, `rag-index*/` and `my-index/`; keep any other index outside the project folder) and delete it when you no longer need it.

## Testing

* `python -m pytest tests/test_rag` runs offline with fake embedding/LLM clients and a fake local Ollama HTTP server (no Ollama, models or network). Chroma tests are skipped if ChromaDB is not installed.
* `tests/test_rag/test_ollama_integration.py` talks to a real Ollama and real models. It is skipped, with the reason shown by `pytest -rs`, unless Ollama is reachable and both models are already installed. It never downloads models.

## Limitations

* **Quality depends on your models.** Small chat models follow the citation rules less reliably and can misstate a cited passage; the code only verifies that cited passages *exist and were provided*, not that they entail the claim. Always open the cited page.
* **`--min-score` is model-dependent.** Cosine scores differ between embedding models. The default 0.30 only removes clearly unrelated passages; it was not tuned on real documents. In one real run (50-page NIST PDF, `nomic-embed-text`) correct answers scored 0.61 to 0.87 and unrelated questions peaked at 0.42, so a value near 0.45 may separate them better (untested). Use `rag ask --retrieve-only` to look at scores for your model and adjust. The abstention decision ultimately rests on the chat model's `INSUFFICIENT_CONTEXT` and the citation check.
* **Embedding prompts:** some embedding models work better with task prefixes (for example `search_query:` for `nomic-embed-text`). The toolkit sends plain text and does not add them.
* **Chunking** is fixed-size character windows with no awareness of sentences, headings or tables. A fact split across a page break is split across chunks. Table and multi-column text may extract in an odd order.
* **Scanned pages** have no text layer and are skipped with a warning; run `ocr searchable` first.
* **Single-hop only:** the model sees the top few passages. Questions that need many pages (summaries, counting, cross-document comparison) are not reliably answered.
* **No per-file delete or update**; use `--overwrite`. The embedding model cannot be changed for an existing index.
* **Ollama must be a recent version** (the `/api/embed` endpoint). Long chunks are truncated by Ollama to the model's context window.
