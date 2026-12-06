# pdf-wrangling-toolkit

PDF Toolkit is a modular Python package for working with PDF files: extracting content, editing pages, generating new PDFs, converting to other formats, adding passwords, and running OCR on scanned pages. You can use it as a Python library or from the command line.

It is a student project built on existing libraries (PyMuPDF, pypdf, pdfplumber, ReportLab, pandas, pytesseract, OpenCV, pdf2docx). It wraps them with consistent page handling, safe output rules and clear error messages. It does not replace them, and several features are best-effort (see [Limitations](#limitations)).

## Contents

- [What is implemented](#what-is-implemented)
- [Requirements](#requirements)
- [Installation](#installation)
- [Quick start](#quick-start)
- [Command-line examples](#command-line-examples)
- [Using it from Python](#using-it-from-python)
- [Optional: ask questions about PDFs (RAG)](#optional-ask-questions-about-pdfs-rag)
- [Tests](#tests)
- [Limitations](#limitations)
- [Documentation map](#documentation-map)

## What is implemented

Status words: **Implemented** works as described and is tested; **Partial** works within clear limits (see [Limitations](#limitations)); **Not implemented** does not exist yet (see the [roadmap](docs/roadmap.md)).

| Area | Status | What you get |
|---|---|---|
| Extraction | Implemented (tables: Partial) | Text (whole file or chosen pages), embedded images, links and URLs, metadata, bookmarks, word and text-block coordinates, vector-drawing summary, annotations and highlights, tables |
| Page editing | Implemented | Extract, remove, reorder, add blank pages, insert pages from another PDF, split, rotate, merge, combine chosen pages of several PDFs, crop |
| Generation | Implemented | Reports and invoices from JSON, text and image watermarks |
| Conversion | Implemented (DOCX: Partial) | PDF to TXT, HTML, PNG/JPEG, Excel, CSV and DOCX |
| Security | Implemented (forms: Partial) | AES-256 passwords and permission flags, decrypt, show permissions, list and fill AcroForm fields, compression |
| OCR | Partial | Printed text via Tesseract; searchable PDFs; image clean-up before OCR |
| Invoice and receipt fields | Partial | Rule-based extraction of numbers, dates, vendor/merchant and amounts, each with the evidence line it came from |
| Command-line interface | Implemented | `python -m pdf_toolkit <group> <command>` for everything above |
| Optional RAG (local semantic search and LLM answers with page citations) | Implemented, optional | Needs ChromaDB and a local Ollama install with models; not needed for anything else; see [its own guide](docs/rag-guide.md) |
| Handwriting OCR, XFA forms, redaction, digital signatures, Streamlit UI, packaging with `pyproject.toml` | Not implemented | Listed in the [roadmap](docs/roadmap.md) |

A feature-by-feature table with function names is in [docs/stage3-features.md](docs/stage3-features.md).

## Requirements

- **Python 3.12** is the version the [setup guide](docs/environment-setup.md) targets and recommends. The code does not declare a minimum version; the test suite also passed on Python 3.13 in the last check (see the [test plan](docs/test-plan.md)). Other versions are untested.
- The Python packages in [`requirements.txt`](requirements.txt).
- **For OCR only:** the Tesseract program and its language data, installed separately (not through `pip`). Without it every other feature still works, and OCR commands stop with an install hint.

## Installation

The full step-by-step guide, including Windows, macOS and Linux and how to install Tesseract, is [docs/environment-setup.md](docs/environment-setup.md). The short version, from the repository root:

```bash
python3.12 -m venv .venv
source .venv/bin/activate            # Windows PowerShell: .venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
```

There is no `pyproject.toml` yet, so the package is not installed. Run it from the repository root with `src` on the path (the tests and `pytest.ini` do this for you):

```bash
# macOS / Linux
export PYTHONPATH=src
# Windows PowerShell
$env:PYTHONPATH = "src"
```

Versions in `requirements.txt` are not pinned, so a future library release can change behaviour.

## Quick start

Create a sample PDF from the bundled JSON example, then read it back:

```bash
python -m pdf_toolkit --help
python -m pdf_toolkit generate report examples/report.json report.pdf
python -m pdf_toolkit extract metadata report.pdf
python -m pdf_toolkit extract text report.pdf --page-headers
python -m pdf_toolkit extract tables report.pdf
```

Check whether OCR is ready on your machine:

```bash
python -m pdf_toolkit ocr check
```

More step-by-step workflows are in the [usage guide](docs/usage.md).

## Command-line examples

Commands look like `python -m pdf_toolkit <group> <command> [arguments]`. Groups: `extract`, `pages`, `generate`, `convert`, `secure`, `ocr`, `intelligence` and the optional `rag`. Add `--help` to any group or command.

```bash
python -m pdf_toolkit extract text report.pdf --pages 1-3
python -m pdf_toolkit extract tables invoice.pdf --json
python -m pdf_toolkit pages extract in.pdf out.pdf --pages 1,3-4
python -m pdf_toolkit pages rotate scan.pdf fixed.pdf --angle 90 --pages 2
python -m pdf_toolkit pages crop in.pdf out.pdf --margins 36 36 36 36   # left bottom right top, in points
python -m pdf_toolkit pages merge a.pdf b.pdf -o merged.pdf
python -m pdf_toolkit generate invoice examples/invoice.json invoice.pdf
python -m pdf_toolkit generate watermark-text in.pdf out.pdf --text DRAFT
python -m pdf_toolkit convert excel invoice.pdf tables.xlsx
python -m pdf_toolkit secure protect in.pdf locked.pdf --ask-user-password --ask-owner-password --no-copy
python -m pdf_toolkit ocr text scan.pdf -o scan.txt
python -m pdf_toolkit intelligence receipt receipt.pdf
```

Rules that apply everywhere:

- **Pages** start at 1: `1-3,5`, `7-` (to the end) or `all`. Invalid ranges are rejected before any work starts.
- **Outputs are explicit and safe.** Commands that write a file take its path. An existing file is replaced only with `--overwrite`, and the input file is never overwritten. PDF outputs must end in `.pdf`.
- **Passwords:** prefer `--password-env VAR` or `--ask-password` (also `--ask-user-password`, `--ask-owner-password`) over `--password TEXT`, which stays in your shell history. Passwords are never printed.
- **Exit codes:** `0` success, `1` the operation failed (bad PDF, wrong password, no tables to save, Tesseract missing...), `2` the command line was invalid.
- `generate report` and `generate invoice` read a JSON file; see [`examples/report.json`](examples/report.json) and [`examples/invoice.json`](examples/invoice.json).

## Using it from Python

```python
import sys; sys.path.insert(0, "src")     # or set PYTHONPATH=src
from pdf_toolkit import extraction, pages, security

text = extraction.extract_text("report.pdf")
tables = extraction.extract_tables("report.pdf")        # [(page_number, DataFrame), ...]
pages.extract_pages("report.pdf", "first.pdf", "1")
security.get_permissions("locked.pdf", password="open-sesame")
```

Every function validates its inputs and raises a `PDFToolkitError` subclass (see `src/pdf_toolkit/exceptions.py`) instead of a raw library error. More examples are in the [usage guide](docs/usage.md) and [docs/stage3-features.md](docs/stage3-features.md). `python examples/stage3_feature_tour.py` runs every feature once (it writes into `examples/output/`).

## Optional: ask questions about PDFs (RAG)

An optional, fully local feature answers questions about your PDFs with page citations: it embeds the text with a local [Ollama](https://ollama.com) embedding model, stores the vectors in a persistent local vector database (ChromaDB), retrieves the passages closest in meaning to your question, and has a local Ollama model write an answer from those passages only. If the documents do not support an answer, it says so. Nothing leaves your computer, and nothing else in the toolkit depends on it.

```bash
python -m pip install -r requirements-rag.txt     # adds ChromaDB (optional dependency)
ollama pull nomic-embed-text && ollama pull llama3.1:8b   # llama3.1:8b is about 5 GB
python -m pdf_toolkit rag index my-index contract.pdf
python -m pdf_toolkit rag ask my-index "How long is the notice period?"
```

Ollama setup, model and URL configuration, re-indexing rules, privacy notes and limitations are in [docs/rag-guide.md](docs/rag-guide.md).

## Tests

```bash
python -m pip install -r requirements.txt
python -m pip install -r requirements-dev.txt
python -m pytest
```

The suite generates its own small PDFs, so nothing needs downloading. Tests that call the real Tesseract engine are skipped when it is not installed (`python -m pytest -rs` shows why). Coverage, known gaps and the latest recorded run are in [docs/test-plan.md](docs/test-plan.md).

## Limitations

- **OCR needs Tesseract.** The Tesseract executable and language data are separate installs ([setup guide](docs/environment-setup.md#4-install-the-tesseract-ocr-engine)). OCR is meant for printed text. **Handwriting OCR may be inaccurate or unusable**, so there is no handwriting mode. Always check OCR output.
- **Conversion and tables depend on layout.** PDF to DOCX is best-effort: multi-column pages, complex or borderless tables, unusual fonts and scanned pages may not convert cleanly, and layout is not preserved in every case. Table extraction works best on tables with drawn borders; `--borderless` is a heuristic (word positions, one table per page, checked on real documents but not guaranteed); tables that span pages arrive as separate tables unless you add `--merge-continued`.
- **Copy/print restrictions may not be honoured by every PDF reader.** Only the user (open) password reliably stops people reading a file. Restrictions also only bind people who do not know the owner password, so use a different owner password from the user password.
- **Cropping hides content, it does not remove it.** Do not use `pages crop` to redact. Watermarks can be removed with PDF editing tools.
- **Forms:** AcroForm fields only (no XFA or flat "print and fill" PDFs).
- **Invoice and receipt extraction is rule-based**, with no AI model. It can miss or misread fields; a person must check the values. Line items are not parsed.
- **No performance claims.** Speed and accuracy have not been measured on real-world document collections; the tests use small generated PDFs.
- **Not packaged yet:** no `pyproject.toml`, so you run it with `PYTHONPATH=src`.

## Documentation map

| Document | Contents |
|---|---|
| [docs/usage.md](docs/usage.md) | Task-by-task workflows with commands and Python examples |
| [docs/lab-report-outline.md](docs/lab-report-outline.md) | Fill-in outline for the Lab 3 report |
| [docs/roadmap.md](docs/roadmap.md) | Current capabilities versus planned improvements |
| [docs/environment-setup.md](docs/environment-setup.md) | Python 3.12, virtual environment, dependencies, Tesseract |
| [docs/github-workflow.md](docs/github-workflow.md) | Git setup, `.gitignore`, commit messages, branches and pull requests |
| [docs/stage3-features.md](docs/stage3-features.md) | Feature map with function names, examples, limitations |
| [docs/test-plan.md](docs/test-plan.md) | What the pytest suite covers and what it does not |
| [docs/rag-guide.md](docs/rag-guide.md) | Optional local question answering (Ollama + vector database) |
| [docs/project-plan.md](docs/project-plan.md) | The staged plan and folder structure |
