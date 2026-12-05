# pdf-wrangling-toolkit

PDF Toolkit for the Data Wrangling Lab 3 assignment: a modular Python package for extracting, editing, generating, converting, securing and OCR-ing PDF files.

**Status:** Stage 5 (pytest suite and [test plan](docs/test-plan.md)) covers the Stage 3 feature modules and the Stage 4 command-line interface (`src/pdf_toolkit/cli.py`). No Streamlit UI yet.

## Setup

To set up Python 3.12, a `.venv` virtual environment, the packages in [`requirements.txt`](requirements.txt) and the Tesseract OCR engine, follow [docs/environment-setup.md](docs/environment-setup.md).

## Project plan

See [docs/project-plan.md](docs/project-plan.md) for the full staged plan, the recommended folder structure, the intended libraries and known limitations.

`.gitkeep` files remain only in folders that are still empty (`tests/samples/`, which stays empty because test PDFs are generated, not stored).

## Features

See [docs/stage3-features.md](docs/stage3-features.md) for the feature map, short examples and limitations, and run `python examples/stage3_feature_tour.py` for a working tour.

## Command-line usage

The CLI uses only Python's built-in `argparse`. There is no `pyproject.toml` yet, so run it as a module from the repository root with `src` on the path:

```bash
# macOS / Linux
PYTHONPATH=src python -m pdf_toolkit --help
# Windows PowerShell
$env:PYTHONPATH = "src"; python -m pdf_toolkit --help
```

Commands look like `pdf-toolkit <group> <command> [arguments]` (write `python -m pdf_toolkit` for `pdf-toolkit`). Groups: `extract`, `pages`, `generate`, `convert`, `secure`, `ocr`, `intelligence`. Add `--help` to any group or command.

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
python -m pdf_toolkit ocr check
python -m pdf_toolkit ocr text scan.pdf -o scan.txt
python -m pdf_toolkit intelligence receipt receipt.pdf
```

Rules that apply everywhere:

- **Pages** start at 1: `1-3,5`, `7-` (to the end) or `all`. Invalid ranges are rejected before any work starts.
- **Outputs are explicit and safe.** Commands that write a file take its path; an existing file is replaced only with `--overwrite`, and the input file is never overwritten. PDF outputs must end in `.pdf`.
- **Passwords:** prefer `--password-env VAR` or `--ask-password` (also `--ask-user-password`, `--ask-owner-password`) over `--password TEXT`, which stays in your shell history. Passwords are never printed, and are masked in error messages.
- **Exit codes:** `0` success, `1` the operation failed (bad PDF, wrong password, no tables, Tesseract missing...), `2` the command line was invalid.
- `generate report` and `generate invoice` read a JSON file; see [`examples/report.json`](examples/report.json) and [`examples/invoice.json`](examples/invoice.json).

Limits worth knowing:

- Encryption copy/print/modify restrictions may not be enforced by all PDF readers. Restrictions also only bind people who do not know the owner password, so set a different owner password from the user password.
- OCR needs the **Tesseract executable and language data installed separately** (see [docs/environment-setup.md](docs/environment-setup.md)) and handles printed text only. Scanned handwriting will not be read reliably and there is no handwriting command.
- Table detection works best on ruled tables (`--borderless` is a rough guess); `convert docx` is best-effort; `secure fill` supports AcroForm fields only (no XFA or flat forms); `pages crop` hides content but does not remove it; invoice/receipt extraction is rule-based and must be checked by a person.

### Optional: ask questions about PDFs (RAG)

```bash
python -m pip install -r requirements-rag.txt
python -m pdf_toolkit rag index my-index contract.pdf
python -m pdf_toolkit rag ask my-index "What is the notice period?"
```

Answers quote the retrieved passages and cite the PDF and page, or say the documents do not support an answer. Everything runs locally; see [docs/rag-guide.md](docs/rag-guide.md) for privacy, setup and limitations.

## Tests

```bash
python -m pip install -r requirements.txt
python -m pip install -r requirements-dev.txt
python -m pytest
```

The suite generates its own small PDFs, so nothing needs downloading. Tests that call the real Tesseract engine are skipped when it is not installed (`python -m pytest -rs` shows why). See [docs/test-plan.md](docs/test-plan.md) for coverage, known limitations and how to run the OCR tests.
