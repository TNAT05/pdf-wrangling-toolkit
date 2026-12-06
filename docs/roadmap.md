# Roadmap

This page separates what the toolkit **does today** from what could be **improved later**. Nothing in sections 2 and 3 exists yet. These are ideas ranked by how realistic they are for a student project, not promises or dates. Where a future item needs a new dependency, it needs the project owner's approval first.

## 1. Current capabilities (for comparison)

| Area | Status | Notes |
|---|---|---|
| Extraction (text, images, links, metadata, bookmarks, coordinates, drawings, annotations) | Implemented | Metadata and bookmarks are only as good as what the PDF declares |
| Table extraction | Partial | Best on tables with drawn borders; borderless is a heuristic (see usage.md) |
| Page editing (extract, remove, add, insert, split, rotate, merge, combine, crop) | Implemented | Crop hides content, it does not remove it |
| Report and invoice generation, text and image watermarks | Implemented | Text watermarks are Latin-1 only |
| Conversion to TXT, HTML, images, Excel, CSV | Implemented | HTML is readable, not pixel-perfect |
| Conversion to DOCX | Partial | Best-effort via pdf2docx; layout is not always preserved |
| Passwords (AES-256), permission flags, decrypt, compression | Implemented | Permission flags are advisory in some readers |
| AcroForm listing and filling | Partial | No XFA or flat forms |
| OCR of printed text, searchable PDFs | Partial | Needs separately installed Tesseract; no handwriting support |
| Invoice and receipt field extraction | Partial | Rules only; no line items; one known failing case (xfail test) |
| Command-line interface | Implemented | `python -m pdf_toolkit`; run with `PYTHONPATH=src` |
| pytest suite | Implemented | Generated sample PDFs; Linux only so far; no coverage percentage |
| Optional local RAG question answering | Implemented, optional | Ollama embeddings, ChromaDB vector store, Ollama answers; quality depends on the models you pull; see [rag-guide.md](rag-guide.md) |

## 2. Near term: finish what exists

Small, low-risk changes that make the current features easier to install and trust.

| Item | Why | Notes |
|---|---|---|
| Packaging with `pyproject.toml` and an installed `pdf-toolkit` command | Removes the need for `PYTHONPATH=src` | Already anticipated by the folder layout in [project-plan.md](project-plan.md); needs no new library |
| Pin or bound dependency versions | `requirements.txt` is unpinned, so a new release can change behaviour | Record the versions that pass the tests |
| Declare the supported Python versions | Docs recommend 3.12 and the suite also passed on 3.13, but the code declares no minimum | Settle it with the packaging step |
| Remove or use `fpdf2` | Installed but unused | Smaller install |
| Fix invoice date and due date on one line | Known failing heuristic, tracked as an `xfail` test in [test-plan.md](test-plan.md) | The test will fail loudly when it is fixed, so remove the marker then |
| Tidy the `--no-header` output | Saved CSV/Excel files start with a `0,1,...` label line | Listed in test-plan "Known limitations" |
| Password options for `convert docx` | It cannot open encrypted PDFs; users must `secure decrypt` first | Small CLI change |
| Run the test suite on Windows and macOS | Only Linux has been run | Record results in the test plan; no new tooling needed |
| Measure test coverage | Currently not measured | Adds a dev dependency (for example `pytest-cov`) that needs approval |

## 3. Medium term: new or deeper features

Each of these is real work and may fall short; try them one at a time.

| Idea | What it would add | Honest caveats |
|---|---|---|
| Better borderless and multi-page tables | Fewer manual fixes | Layout-dependent by nature; needs a set of real sample PDFs to tune against |
| Invoice line items and more label vocabularies | Rows, other languages and wording | Still rule-based; each new format needs tests |
| Improved OCR preprocessing and per-language guidance | Better results on poor scans | Tesseract remains the engine; accuracy depends on the scan |
| Simple web interface (Streamlit) | A friendlier front end for the CLI features | The project plan allowed either a CLI or Streamlit; only the CLI exists. Streamlit would be a new dependency |
| Real redaction | Actually removing text under black boxes | Cropping does not do this today; PyMuPDF has redaction tools to evaluate, and results must be verified by extracting text afterwards |
| XFA form support | Forms that AcroForm code cannot handle | Complex and rarely documented; may not be worth it |
| Digital signatures (sign and verify) | Integrity and authorship | Needs new dependencies, certificates and careful security review |
| Text watermarks beyond Latin-1 | Other alphabets | Needs a bundled font and its licence checked |
| Optional RAG improvements | Tuning `--min-score` on real documents, sentence-aware chunking, re-ranking, per-file delete | Measure first (the real-Ollama tests are the starting point). See the "Limitations" section of [rag-guide.md](rag-guide.md) |

## 4. Research and stretch goals

- **Handwriting recognition.** Tesseract is unreliable on handwriting, and the toolkit offers no handwriting mode. A different engine (for example a trained model) would be a new dependency, and results would have to be evaluated on real samples before any claim is made.
- **Layout-faithful DOCX conversion.** pdf2docx rebuilds layout from positions and has inherent limits; a better result may need a different approach or manual post-editing.
- **Evaluation set.** A small, licence-clean collection of real PDFs (scans, tables, forms) with expected outputs, so accuracy of OCR, table and field extraction can be measured rather than described.
- **Dependency risk.** pdf2docx still imports PyMuPDF's legacy `fitz` name (see [environment-setup.md](environment-setup.md)); if a PyMuPDF release removes it, DOCX conversion would need a replacement or a pinned version.

## 5. Out of scope for now

- Cloud services or external APIs for document processing (privacy and cost).
- Guarantees that copy/print restrictions are enforced; that depends on each PDF reader, not on this toolkit.
- Performance claims: no benchmarks exist.

## How to propose a change

Pick one row, write down the acceptance check first (what command or test should behave differently), and add tests alongside the code, following the patterns in [test-plan.md](test-plan.md). Keep the documentation honest: mark new features Partial until their limits are known, and update the table in section 1.
