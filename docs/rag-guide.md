# RAG guide: ask questions about your PDFs (optional, Stage 6)

RAG (retrieval-augmented generation) means: find the passages of your PDFs that match a question, then answer **only** from those passages and cite where they came from. This feature is optional. The rest of the toolkit never imports it.

## What is included (and what is not)

| Step | Implementation | Runs where |
|---|---|---|
| Extract text per page | the toolkit's existing `extraction.extract_text_per_page` (PyMuPDF) | local |
| Chunk with overlap | `rag/chunking.py`, configurable size and overlap | local |
| Embed | `HashingEmbedder`: word-overlap vectors, no model | local |
| Store and search | NumPy matrix + JSON files, exact cosine search | local |
| Answer | local **extractive** answerer: quotes the best sentences with `[n]` markers | local |
| LLM (optional) | `OllamaLLM`: a local Ollama server on this computer (`--llm ollama`); default is the quoter | local |

So out of the box nothing leaves your computer and no account or key is needed. The trade-off is quality: see Limitations.

## Optional: answers written by a local model (Ollama)

Install Ollama from <https://ollama.com>, start it, and pull a model yourself (a one-time multi-GB download that this toolkit never triggers), for example `ollama pull llama3.2`. Then:

```bash
python -m pdf_toolkit rag ask my-index "What is the notice period?" --llm ollama --model llama3.2
```

The toolkit calls `http://localhost:11434/api/generate` using only the standard library. Only `localhost`, `127.0.0.1` and `[::1]` are accepted as the host, so document text cannot be sent to another machine by mistake, and no key is needed. The model gets the numbered passages plus rules (answer only from them, cite `[n]`, reply `INSUFFICIENT_CONTEXT` otherwise); its citations are re-checked as described below. Not run against a real Ollama install in testing: the tests use a fake local server, so check your first answers by hand. Small models follow the citation rules less reliably; an uncited answer is rejected as unsupported.

## Setup

```bash
python -m pip install -r requirements.txt
python -m pip install -r requirements-rag.txt      # only NumPy today
```

## Index, then ask

```bash
python -m pdf_toolkit rag index my-index contract.pdf handbook.pdf
python -m pdf_toolkit rag ask my-index "What is the notice period?"
python -m pdf_toolkit rag info my-index
```

Example output:

```
The notice period is thirty days. [1]

Sources:
  [1] contract.pdf, page 4 (score 0.41): The notice period is thirty days ...
```

If the documents do not support an answer you get `The indexed documents do not contain enough information to answer this question.` plus the reason, and the closest passages are listed as *not used as support* (exit code is still 0). Add `--json` for machine-readable output.

Indexing and asking are separate, explicit commands. `rag index` never replaces anything: an existing index folder needs `--append` (add PDFs; identical files are skipped) or `--overwrite` (replace; only a folder that already holds an index is replaced). Nothing is written if no PDF yields text.

Options: `--chunk-size` (characters, default 800), `--overlap` (default 150, must be smaller than the chunk size), `--top-k` (passages retrieved, default 4), `--min-score` (default 0.12), `--password-env`/`--ask-password` for encrypted PDFs.

## How page citations are preserved

Chunks are made **inside one page** and never cross a page break, so the page number is exact. Every chunk carries `source` (file name), `page` (1-based), its position and the file's SHA-256 through the index files. A citation is built from that stored metadata for the passage numbers the answer actually used. If a language model is used, its own text is never trusted for citations: markers for passages that do not exist are removed, and a reply that cites no retrieved passage is rejected as unsupported. Two different files with the same name cannot share one index, so a citation is never ambiguous.

## Not supported means not supported

A question is declared unsupported when (a) no passage reaches `--min-score`, (b) the retrieved passages share no content word with the question, (c) a connected model says `INSUFFICIENT_CONTEXT`, or (d) the model's reply has no valid citation. In case (a) the model is not called at all.

## Using Python

```python
from pdf_toolkit.rag import build_index, RAGIndex
build_index(["contract.pdf"], "my-index", chunk_size=600, overlap=100)
answer = RAGIndex.load("my-index").ask("What is the notice period?")
print(answer.supported, answer.answer, [(c.source, c.page) for c in answer.citations])
```

Custom embedders and LLMs only need `embed(texts)`, `spec()`, `name`, `dimension` and `generate(prompt)`, `name`. The tests use fakes of both, so they need no network, key or model download.

## Privacy and data flow

* Today: **no network use.** Text extraction, embedding, search and answering all run on your computer.
* The index folder (`manifest.json`, `chunks.json`, `vectors.npy`) **contains the text of your documents**. Treat it like the PDFs: do not commit it (the repository `.gitignore` covers index folders named `.rag/`, `rag-index*/` or `my-index/`; keep any other index outside the project folder), and delete it when you no longer need it.
* Ollama keeps everything on this computer. If an external LLM or embedding API were ever connected, the question and the retrieved passages (or all chunk text, for embeddings) would be sent to that provider. That would need your approval, a key supplied through an environment variable (never stored in files), and documentation here.

## Limitations

* **Retrieval is lexical.** The built-in embedder matches shared words, not meaning: synonyms ("car" vs "automobile"), paraphrases and other languages are missed, and a question that merely shares a common word with a page can pass the relevance check. `--min-score` is a trade-off; the default was tuned on a few synthetic examples only.
* **The built-in answerer only quotes.** It cannot combine facts across passages, do arithmetic or summarise. A quoted sentence can be correct and still not answer the exact question: always open the cited page.
* **Chunking:** fixed-size character windows split on whitespace, with no awareness of sentences, headings or tables. A fact split across a page break is split across chunks. Table and multi-column text may extract in an odd order.
* **Scanned pages** have no text layer and are skipped with a warning; run `ocr searchable` first.
* **Scale:** exact search over every chunk is fine for tens of thousands of chunks, not millions. No incremental delete: re-index with `--overwrite`.
* **With an LLM:** citations are verified to exist, but the model can still misstate what a cited passage says; page numbers it writes in its own prose are not checked.

## Decisions

* **Answer generation:** a local Ollama model was chosen (2026-12-05). External LLM APIs are not integrated.
* **Embeddings:** still the built-in lexical embedder. A local `sentence-transformers` model would improve matching (roughly 1-2 GB with PyTorch, one-time model download) but has not been added; it needs a separate go-ahead.
