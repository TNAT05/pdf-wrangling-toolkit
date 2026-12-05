# PDF Toolkit: Project Plan and Folder Structure

**Course:** Data Wrangling, Lab 3
**Current stage:** Stage 1 (project plan and folder structure). No application code, dependencies, tests or sample PDFs are added at this stage.

This document is the roadmap for building PDF Toolkit, a modular Python package for extracting, editing, generating, converting, securing and OCR-ing PDF files. It is written so that a student can reproduce the project from scratch and extend it one stage at a time.

---

## 1. Stages

Each stage builds on the one before it. Finish and commit a stage before starting the next.

| # | Stage | Main output | Status |
|---|-------|-------------|--------|
| 1 | Project plan and folder structure | This document and the empty folder skeleton | In progress |
| 2 | Environment setup | Python version, `requirements*.txt`, `pyproject.toml`, Tesseract install notes | Not started |
| 3 | Modular feature implementation | Code in `src/pdf_toolkit/` | Not started |
| 4 | User interface | `cli.py` or a simple Streamlit app | Not started |
| 5 | Testing | pytest suite in `tests/` with sample PDFs | Not started |
| 6 | Optional RAG system | Only built if explicitly requested | Not planned |
| 7 | Documentation | README, usage guide, lab report outline, roadmap | Not started |
| 8 | GitHub workflow | `.gitignore`, commit conventions, branching, initial commits | Not started |

### Stage 1: Project plan and folder structure
- Record the stages, the intended libraries and the folder layout (this file).
- Optionally create the empty folder skeleton so later stages have a place to land.

### Stage 2: Environment setup
- Choose and document a supported Python version (to be confirmed against each library's current requirements; Python 3.10+ is a reasonable starting assumption).
- Create a virtual environment and list runtime dependencies in `requirements.txt` and development tools (pytest, linters) in `requirements-dev.txt`.
- Describe the project in `pyproject.toml` using the `src/` layout.
- Install the Tesseract OCR engine, which is a separate program, not a pip package. `pytesseract` only calls it.
  - **Windows:** install a Tesseract build (for example the installer linked from the official Tesseract documentation) and add it to `PATH`, or set `pytesseract.pytesseract.tesseract_cmd`.
  - **Linux (Debian/Ubuntu):** `sudo apt install tesseract-ocr` plus any extra language packs.
  - **macOS:** `brew install tesseract`.
  - Verify with `tesseract --version`.

### Stage 3: Modular feature implementation
For each module in `src/pdf_toolkit/`:
- State which library is used and briefly why.
- Write typed functions with docstrings (arguments, return value, raised exceptions).
- Give a short usage example.
- List common errors and how to fix them (for example a missing Tesseract binary, an encrypted input file, or a scanned PDF with no text layer).
- Raise project-specific errors from `exceptions.py` instead of leaking low-level library errors.

### Stage 4: Interface
- Either a command-line interface in `cli.py` (for example with `argparse`) or a simple Streamlit app. Pick one first; the other can come later.

### Stage 5: Testing
- A pytest plan with one test folder per package area.
- Small, license-safe sample PDFs in `tests/samples/` (text-based, scanned, encrypted, with tables, with forms).
- Shared fixtures in `tests/conftest.py`.

### Stage 6: Optional RAG system
- Not part of the default plan. Only designed and built if requested later.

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
    └── basic_workflow.py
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
| `cli.py` | Command-line entry point (Stage 4) |
| `tests/` | pytest suite mirroring the package layout (Stage 5) |
| `docs/` | Usage guide, lab report outline, roadmap (Stage 7) |
| `examples/` | Runnable end-to-end example (Stage 7) |

The `src/` layout keeps the package out of the import path until it is installed (for example with `pip install -e .`), which catches packaging mistakes early.

---

## 3. Intended libraries

These are planned, not yet installed. Exact versions and capabilities are confirmed in Stage 2.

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

- [ ] Minimum Python version supported by every library in the list.
- [ ] Whether `pymupdf` or `pypdf` is the better fit for each page and security operation.
- [ ] Which encryption algorithms (for example AES-256) the chosen library supports for writing.
- [ ] How well `pdfplumber` handles borderless tables in the sample PDFs.
- [ ] Whether HTML conversion should use PyMuPDF's built-in output or another approach.
- [ ] How much compression is realistically achievable and with which library.
- [ ] Tesseract language packs needed for the sample documents.
- [ ] Whether both `reportlab` and `fpdf2` are needed, or one is enough.
- [ ] CLI (`argparse`) vs Streamlit for Stage 4.
