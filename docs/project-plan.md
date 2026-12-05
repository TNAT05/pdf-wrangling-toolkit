# PDF Toolkit: Project Plan and Folder Structure

**Course:** Data Wrangling, Lab 3
**Current stage:** Stage 7 (documentation). Stages 1 to 6 are done; Stage 8 (GitHub workflow) has not started. There is no Streamlit UI.

This document is the roadmap for building PDF Toolkit, a modular Python package for extracting, editing, generating, converting, securing and OCR-ing PDF files. It is written so that a student can reproduce the project from scratch and extend it one stage at a time.

---

## 1. Stages

Each stage builds on the one before it. Finish and commit a stage before starting the next.

| # | Stage | Main output | Status |
|---|-------|-------------|--------|
| 1 | Project plan and folder structure | This document and the empty folder skeleton | Done |
| 2 | Environment setup | Python version, `requirements*.txt`, Tesseract install notes | Done (see [environment-setup.md](environment-setup.md)); `pyproject.toml` and version pinning not done, see [roadmap.md](roadmap.md) |
| 3 | Modular feature implementation | Code in `src/pdf_toolkit/` | Done (see [stage3-features.md](stage3-features.md)) |
| 4 | User interface | `cli.py` or a simple Streamlit app | Done: `cli.py` (argparse); no Streamlit app (see [roadmap.md](roadmap.md)) |
| 5 | Testing | pytest suite in `tests/` with generated sample PDFs | Done (see [test-plan.md](test-plan.md)) |
| 6 | Optional RAG system | Only built if explicitly requested | Done (requested; optional, local Ollama + vector database; see [rag-guide.md](rag-guide.md)) |
| 7 | Documentation | README, usage guide, lab report outline, roadmap | Done: [README](../README.md), [usage.md](usage.md), [lab-report-outline.md](lab-report-outline.md), [roadmap.md](roadmap.md) |
| 8 | GitHub workflow | `.gitignore`, commit conventions, branching, initial commits | Written ([guide](github-workflow.md)) |

### Stage 1: Project plan and folder structure
- Record the stages, the intended libraries and the folder layout (this file).
- Optionally create the empty folder skeleton so later stages have a place to land.

### Stage 2: Environment setup
Full instructions: [environment-setup.md](environment-setup.md).
- Python 3.12 in a `.venv` virtual environment.
- Runtime dependencies listed (unpinned for now) in `requirements.txt` at the repository root.
- Tesseract OCR installed separately, since `pytesseract` only calls the `tesseract` program.
- `requirements-dev.txt` (pytest) was added in Stage 5. Still to do: `pyproject.toml` with the `src/` layout, linters, and pinned versions (see [roadmap.md](roadmap.md)).

### Stage 3: Modular feature implementation
For each module in `src/pdf_toolkit/`:
- State which library is used and briefly why.
- Write typed functions with docstrings (arguments, return value, raised exceptions).
- Give a short usage example.
- List common errors and how to fix them (for example a missing Tesseract binary, an encrypted input file, or a scanned PDF with no text layer).
- Raise project-specific errors from `exceptions.py` instead of leaking low-level library errors.

### Stage 4: Interface
- A command-line interface in `cli.py` using `argparse` was chosen and built. A Streamlit app was not built.

### Stage 5: Testing
- A pytest plan with one test folder per package area.
- Small, license-safe sample PDFs in `tests/samples/` (text-based, scanned, encrypted, with tables, with forms).
- Shared fixtures in `tests/conftest.py`.

### Stage 6: Optional RAG system
- Not part of the default plan. It was requested and built as an optional local feature, later upgraded from word-matching retrieval to Ollama embeddings, a persistent ChromaDB index and Ollama-written answers; see [rag-guide.md](rag-guide.md).

### Stage 7: Documentation
- `README.md`: purpose, install, quick start.
- `docs/usage.md`: task-by-task usage guide.
- `docs/lab-report-outline.md`: outline for the Lab 3 report.
- `docs/roadmap.md`: future improvements.

### Stage 8: GitHub workflow
- Initialise the repository and add a Python `.gitignore` (virtual environments, `__pycache__/`, build outputs, generated PDFs).
- Use a commit convention such as Conventional Commits (`feat:`, `fix:`, `docs:`, `test:`, `chore:`).
- Use short-lived feature branches (for example `feature/extraction-text`) merged into `main` through pull requests.
- Make small initial commits: skeleton, then environment, then each module.

---

## 2. Recommended folder structure

```
pdf-toolkit/
├── pyproject.toml
├── requirements.txt
├── requirements-dev.txt
├── README.md
├── .gitignore
├── src/
│   └── pdf_toolkit/
│       ├── __init__.py
│       ├── exceptions.py
│       ├── extraction/
│       │   ├── __init__.py
│       │   ├── text.py
│       │   ├── images.py
│       │   ├── links.py
│       │   ├── tables.py
│       │   ├── metadata.py
│       │   ├── navigation.py
│       │   ├── layout.py
│       │   └── annotations.py
│       ├── pages/
│       │   ├── __init__.py
│       │   ├── edit.py
│       │   ├── combine.py
│       │   └── crop.py
│       ├── generation/
│       │   ├── __init__.py
│       │   ├── reports.py
│       │   ├── invoices.py
│       │   └── watermarks.py
│       ├── conversion/
│       │   ├── __init__.py
│       │   ├── text.py
│       │   ├── docx.py
│       │   ├── spreadsheets.py
│       │   ├── html.py
│       │   └── images.py
│       ├── security/
│       │   ├── __init__.py
│       │   ├── encryption.py
│       │   ├── forms.py
│       │   └── compression.py
│       ├── ocr/
│       │   ├── __init__.py
│       │   ├── preprocessing.py
│       │   └── recognize.py
│       ├── intelligence/
│       │   ├── __init__.py
│       │   ├── receipts.py
│       │   └── invoices.py
│       └── cli.py
├── tests/
│   ├── conftest.py
│   ├── samples/
│   ├── test_extraction/
│   ├── test_pages/
│   ├── test_generation/
│   ├── test_conversion/
│   ├── test_security/
│   ├── test_ocr/
│   └── test_intelligence/
├── docs/
│   ├── usage.md
│   ├── lab-report-outline.md
│   └── roadmap.md
└── examples/
    └── stage3_feature_tour.py
```

### What each part is for

| Path | Purpose |
|------|---------|
| `src/pdf_toolkit/exceptions.py` | Project-specific exception classes |
| `extraction/` | Read content out of PDFs: text, images, links, tables, metadata, bookmarks/outline (`navigation`), positional layout and annotations |
| `pages/` | Page-level operations: rotate, delete, reorder (`edit`), merge and split (`combine`), crop |
| `generation/` | Create new PDFs: reports, invoices, watermarks |
| `conversion/` | Convert PDFs to text, Word, spreadsheets, HTML and images |
| `security/` | Encryption and passwords, form fields, file-size compression |
| `ocr/` | Image clean-up before OCR and the OCR call itself |
| `intelligence/` | Rule-based field extraction from receipts and invoices, built on extraction and OCR |
| `cli.py`, `__main__.py` | Command-line entry point (Stage 4), run as `python -m pdf_toolkit` |
| `tests/` | pytest suite mirroring the package layout (Stage 5) |
| `docs/` | Usage guide, lab report outline, roadmap (Stage 7) |
| `examples/` | Runnable feature tour (`stage3_feature_tour.py`) and the JSON inputs for `generate report` and `generate invoice` |

The `src/` layout keeps the package out of the import path until it is installed (for example with `pip install -e .`), which catches packaging mistakes early.

---

## 3. Intended libraries

These are listed in `requirements.txt` (Stage 2). Exact versions are pinned and capabilities confirmed in later stages.

| Library | Planned use (to be verified) |
|---------|-------------------------------|
| `pymupdf` | Fast text, image, link, metadata, outline and annotation access; page rendering to images |
| `pypdf` | Merging, splitting, rotating, cropping, encryption and form fields |
| `pdfplumber` | Table extraction and character-level layout information |
| `reportlab` | Programmatic report and invoice generation, watermarks |
| `fpdf2` | Lightweight alternative for simple generated PDFs |
| `pandas` | Holding extracted tables as DataFrames |
| `openpyxl` | Writing tables to Excel files |
| `pytesseract` | Python wrapper around the Tesseract OCR engine |
| `opencv-python` | Image preprocessing before OCR (grayscale, thresholding, deskewing) |
| `pdf2docx` | PDF to Word conversion |
| `pillow` | General image handling between steps |

**Licensing note to check in Stage 2:** PyMuPDF is distributed under AGPL or a commercial licence. That is usually fine for coursework, but confirm it suits how the project will be shared.

---

## 4. Known limitations

- **Handwriting OCR:** Tesseract is designed mainly for printed text. Accuracy on handwriting can be low, and results depend heavily on scan quality and preprocessing.
- **PDF encryption restrictions:** Permission flags (such as "no printing" or "no copying") are advisory. Not every PDF reader honours them, so they should not be treated as strong protection. Only the open (user) password actually blocks reading.
- **Scanned PDFs:** Text extraction returns little or nothing when a PDF has no text layer; OCR is needed instead.
- **Table extraction:** Results vary with how a table is drawn; complex or borderless tables may need manual tuning.
- **PDF to Word/HTML conversion:** Layout fidelity varies by document; complex layouts may not convert cleanly.

---

## 5. Items to verify later

These are open questions, not claims. Check each one against current official documentation before relying on it.

- [x] Minimum Python version supported by every library in the list (Python 3.12 chosen; see [environment-setup.md](environment-setup.md)).
- [ ] Whether `pymupdf` or `pypdf` is the better fit for each page and security operation.
- [ ] Which encryption algorithms (for example AES-256) the chosen library supports for writing.
- [ ] How well `pdfplumber` handles borderless tables in the sample PDFs.
- [ ] Whether HTML conversion should use PyMuPDF's built-in output or another approach.
- [ ] How much compression is realistically achievable and with which library.
- [ ] Tesseract language packs needed for the sample documents.
- [ ] Whether both `reportlab` and `fpdf2` are needed, or one is enough.
- [ ] CLI (`argparse`) vs Streamlit for Stage 4.
