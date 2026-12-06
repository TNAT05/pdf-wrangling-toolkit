# Lab report outline: PDF Toolkit (Data Wrangling, Lab 3)

This is a fill-in outline for your lab report. Each section says **what to write** and **where to find the facts** in this repository. Prompts in *italics* are for you to answer; delete them as you go. Everything in square brackets `[like this]` is a blank for you to fill from your own work.

**Do not invent results.** Every number, screenshot or sample output in your report must come from something you ran yourself. If you did not measure something (speed, accuracy on real documents, results on Windows or macOS), say so instead of estimating. The repository records what was checked and what was not: see [test-plan.md](test-plan.md).

Suggested length: 4 to 8 pages plus appendices. Check your course brief for the required format and word count; this outline does not replace it.

---

## Title page

- Title: *e.g. "PDF Toolkit: a Python package for extracting, editing and converting PDF files"*
- Name, student ID, course (Data Wrangling), lab number (Lab 3), date, lecturer
- Link to your repository: `[repository URL]`, and the commit you are reporting on: `[commit hash]`

## 1. Objective

*In 3 to 6 sentences:*

- What problem does the project solve? (PDF is a hard format to wrangle: text, tables, images and scans all need different tools.)
- What did the lab ask you to build? `[paste or summarise the lab brief]`
- What does "done" mean for your project? (Say which features you implemented, and which you decided to leave out and why.)

*Where to look:* [README.md](../README.md) ("What is implemented") and [project-plan.md](project-plan.md).

## 2. Tools and libraries

Present a table: library, what you used it for, why you chose it, and one limitation you ran into.

| Library | Used for | Why chosen | Limitation you observed |
|---|---|---|---|
| `pymupdf` | `[e.g. text, images, links, rendering, encryption]` | `[your reason]` | `[your observation]` |
| `pypdf` | `[...]` | `[...]` | `[...]` |
| `pdfplumber` | `[...]` | `[...]` | `[...]` |
| `reportlab` | `[...]` | `[...]` | `[...]` |
| `pandas`, `openpyxl` | `[...]` | `[...]` | `[...]` |
| `pytesseract` + Tesseract | `[...]` | `[...]` | `[...]` |
| `opencv-python`, `Pillow` | `[...]` | `[...]` | `[...]` |
| `pdf2docx` | `[...]` | `[...]` | `[...]` |
| `pytest` | `[...]` | `[...]` | `[...]` |

Also state: Python version `[the version you used]`, operating system `[yours]`, Tesseract version and language data `[output of python -m pdf_toolkit ocr check]`.

*Points to cover:*

- **Tesseract is not a Python package.** It is a separate program (and language data) you install outside `pip`. Explain how you installed it.
- `fpdf2` is in `requirements.txt` but not used by the code (ReportLab covers generation); you may mention this as a clean-up item.
- PyMuPDF's AGPL/commercial licence: say whether it suits how you share the project ([environment-setup.md](environment-setup.md) has the note).

*Where to look:* [requirements.txt](../requirements.txt), [environment-setup.md](environment-setup.md), [stage3-features.md](stage3-features.md) (feature map, with the library behind each function).

## 3. Method

Describe how you built it, so a reader could reproduce it.

### 3.1 Design

- The package layout (`extraction`, `pages`, `generation`, `conversion`, `security`, `ocr`, `intelligence`, plus the command-line interface) and why one folder per task area. `[add your own diagram or tree]`
- Conventions you chose: 1-based page ranges, never overwrite an output (or the input) silently, project-specific exceptions with actionable messages.
- The staged approach (plan, environment, features, interface, tests, optional extras, documentation).

*Where to look:* [project-plan.md](project-plan.md), [stage3-features.md](stage3-features.md) ("Conventions").

### 3.2 Implementation

For two or three features of your choice, explain how they work and what you decided. Good candidates:

- Table extraction (ruled tables by default, `table_settings` for borderless tables)
- OCR (render page to image, pre-process, recognise, optionally rebuild a searchable PDF)
- Encryption (AES-256, user vs owner password, advisory permission flags)
- Invoice/receipt fields (rules plus an `evidence` line and `confidence` label for every value)

*Prompts:* What alternatives did you consider? What went wrong first and how did you fix it? `[your account]`

### 3.3 Interface

Explain how the command line is organised (`python -m pdf_toolkit <group> <command>`), including exit codes, and how passwords are handled safely (`--password-env`, `--ask-password`). Optional: screenshots of the `--help` output `[your screenshots]`.

*Where to look:* [README.md](../README.md), [usage.md](usage.md).

### 3.4 Testing method

- How the pytest suite is organised, and that test PDFs are generated rather than stored.
- What the tests check beyond "no crash" (for example page content after editing, permission flags stored in the file).
- What the tests deliberately do not check.

*Where to look:* [test-plan.md](test-plan.md).

### 3.5 Optional extension (only if you include it)

If your report covers the optional local question-answering (RAG) feature, summarise it in a short paragraph and refer to [rag-guide.md](rag-guide.md). Do not repeat its details here, and leave this section out if your course does not ask for it.

## 4. Results

Report only what you ran. Suggested content:

### 4.1 Feature status

Fill this in from your own testing. The "status in the repository" column is taken from the documentation; the last column is yours.

| Feature | Status in the repository | What you tried | What happened |
|---|---|---|---|
| Text extraction | Implemented | `[file, command]` | `[observed]` |
| Table extraction | Partial (layout-dependent) | `[...]` | `[...]` |
| Page editing | Implemented | `[...]` | `[...]` |
| Report and invoice generation | Implemented | `[...]` | `[...]` |
| Conversion to TXT/HTML/images/Excel/CSV | Implemented | `[...]` | `[...]` |
| Conversion to DOCX | Partial (best-effort) | `[...]` | `[...]` |
| Passwords and permissions | Implemented (restrictions advisory) | `[...]` | `[...]` |
| AcroForm filling | Partial | `[...]` | `[...]` |
| OCR of printed text | Partial | `[...]` | `[...]` |
| Invoice/receipt fields | Partial (rule-based) | `[...]` | `[...]` |

### 4.2 Test results

Run `python -m pytest` yourself and paste the **summary line you actually get**: `[passed / failed / skipped / xfailed counts, Python version, OS, whether Tesseract was installed]`. The test plan records the maintainers' last run, but your own run is the evidence for your report. Explain any skipped tests (`python -m pytest -rs` gives the reason) and the one expected failure (`xfail`) described in [test-plan.md](test-plan.md) section 5.

### 4.3 Worked examples

Choose two or three short end-to-end examples. For each: the input file (and where it came from, with licence), the command, the output, and your assessment of its quality. `[your examples]` The sample files `examples/report.json` and `examples/invoice.json` generate PDFs you can use without licensing questions.

### 4.4 Measurements (only if you took them)

If you timed anything or measured OCR/extraction accuracy, give the method (documents, number of runs, hardware) and the raw numbers `[your data]`. If you did not, write "not measured" rather than quoting a figure.

### 4.5 Real-Ollama RAG run (measured by the project author)

Document: `NIST.AI.100-1.pdf` (50 pages, 178 chunks), embeddings `nomic-embed-text`, default `--min-score 0.30`, run on the author's own machine with a real local Ollama.

**Chat model choice.** With `llama3.2` the question about the four core functions of the AI RMF received an uncited answer, and the toolkit refused it (a false refusal, the same weakness seen earlier as a bare `[1]` reply). The default chat model was therefore changed to `llama3.1:8b` (about 5 GB). `--chat-model` and `PDF_TOOLKIT_CHAT_MODEL` still override it.

Results with `llama3.1:8b` (score = best retrieved passage):

| # | Question | Outcome | Page(s) | Score |
|---|----------|---------|---------|-------|
| 1 | Four core functions of the AI RMF | correct | 25 | 0.78 |
| 2 | What is GOVERN? | correct | 26 | 0.77 |
| 3 | Trustworthy AI characteristics | correct | 17 | 0.87 |
| 4 | Who published it and when | partial: names NIST, no year | 8 | 0.74 |
| 5 | Reworded: post-launch monitoring | correct | 19 | 0.78 |
| 6 | Reworded: unfair outcomes | correct | 22, 23 | 0.77, 0.72 |
| 7 | MAP vs MEASURE (two-page question) | weak: only MEASURE answered | 33 | 0.61 |
| 8 | Unrelated (cookies; World Cup) | both refused | n/a | 0.39, 0.42 |

**Observation.** Correct answers scored 0.61 to 0.87 while unrelated questions peaked at 0.42, so the 0.30 default `--min-score` is low. A value near 0.45 may separate the two better, but this was **not tested** and the default was not changed. Limits: one document, eight questions, one run each; question 7 shows multi-page comparison questions remain weak.

## 5. Discussion and limitations

Be specific and honest. A good report shows the writer understands where the tool breaks. Start from this list, and add what you observed:

- **OCR depends on an external program** and on scan quality, resolution and language data. It is meant for printed text; **handwriting OCR may be inaccurate**, and the toolkit has no handwriting mode.
- **Table extraction and PDF conversion depend on document layout.** Borderless, merged-cell and multi-page tables need manual checking. PDF to DOCX does not preserve every layout.
- **Copy/print restrictions may not be honoured by every PDF reader.** Only the open password reliably blocks reading.
- **Cropping is not redaction**, and watermarks can be removed.
- **Forms:** AcroForm fields only (no XFA).
- **Rule-based extraction** of invoice and receipt fields misses unusual formats; the one known failure is an invoice date and due date on the same line.
- **Testing limits:** generated synthetic PDFs only, run on `[your OS]`; coverage percentage and real-world documents not measured; library versions are not pinned.
- **Packaging:** not installable yet (no `pyproject.toml`).

*Prompts:* Which limitation surprised you most? Which would matter most to a real user? What would you change first? (The [roadmap](roadmap.md) lists realistic next steps; you can cite it.)

## 6. Conclusion

In one paragraph, answer: Did the project meet the objective? What works well, what is only partial, and what did you learn about wrangling PDFs? `[your conclusion, supported only by your own results]`

## 7. Future work

Pick two or three items from the [roadmap](roadmap.md) and say why you chose them. Keep implemented features and planned features clearly separate.

## References

List what you actually used: library documentation (for example PyMuPDF, pypdf, pdfplumber, ReportLab, pandas, Tesseract), the PDF specification if you consulted it, and course material. Use the citation style your course requires. `[your references]`

## Appendices (optional)

- A: Repository structure `[paste tree]`
- B: Command reference `[output of python -m pdf_toolkit --help]`
- C: Full test output `[paste]`
- D: Environment details `[python --version; pip freeze; tesseract --version]`
- E: AI assistance statement, if your course requires one `[describe how you used AI tools, following your course policy]`

---

## Checklist before you submit

- [ ] Every result in section 4 came from a run you did, and each says which file/command produced it.
- [ ] Limitations are stated plainly; nothing claims perfect layout preservation, perfect OCR or guaranteed security.
- [ ] Planned features (roadmap) are not described as if they were finished.
- [ ] Commands in the report work as written (try them from a clean checkout).
- [ ] No passwords, personal documents or private data appear in screenshots or samples.
- [ ] Sections follow your course brief's required headings and length.
