# Environment Setup (Stage 2)

This guide sets up a Python environment for PDF Toolkit that you can reproduce on Windows, macOS or Linux. Follow the sections in order. Every command is meant to be run from the repository root (the folder that contains `requirements.txt`).

**What you will have at the end:**

- Python 3.12 inside a project virtual environment called `.venv`
- The Python packages from [`requirements.txt`](../requirements.txt)
- The Tesseract OCR program, which `pytesseract` needs
- A quick check that everything imports and runs

---

## 1. Python version: use Python 3.12

Use **Python 3.12** for this project.

**Why 3.12:**

- **Still supported.** Python 3.12 receives security fixes until October 2028 (scheduled). See the official [Status of Python versions](https://devguide.python.org/versions/) page. Python 3.10 has already reached end of life.
- **Mature package support.** Every package in `requirements.txt` publishes ready-made wheels for 3.12, so students do not need a compiler. PyMuPDF's [installation guide](https://pymupdf.readthedocs.io/en/latest/installation.html) lists wheels for Windows, macOS and Linux that work on Python 3.12.
- **Meets every minimum.** Some packages already require newer Python versions (for example, recent `fpdf2` releases need Python 3.11 or later), and 3.12 meets them all.

Newer versions such as 3.13 will probably work too, but 3.12 is the version this guide has been tested with. Using the same version as everyone else on the project avoids "works on my machine" problems.

### Installing Python 3.12

Python 3.12 is now in its security-fix phase, so python.org only publishes source code for new 3.12 releases. **Python 3.12.10 is the last 3.12 release with Windows and macOS installers**, and it is fine for coursework.

| Operating system | How to get Python 3.12 |
|------------------|------------------------|
| Windows | Download the "Windows installer (64-bit)" from the [Python 3.12.10 release page](https://www.python.org/downloads/release/python-31210/). If you use the new [Python install manager](https://docs.python.org/3/using/windows.html), run `py install 3.12` instead. |
| macOS | Download the "macOS 64-bit universal2 installer" from the [Python 3.12.10 release page](https://www.python.org/downloads/release/python-31210/), or install the Homebrew formula with `brew install python@3.12` ([formula page](https://formulae.brew.sh/formula/python@3.12)). |
| Ubuntu 24.04 / Debian | Ubuntu 24.04 ships Python 3.12. Install the venv module with `sudo apt install python3.12-venv`. On other distributions, use your package manager or the [python.org downloads](https://www.python.org/downloads/). |

Check that Python 3.12 is available:

```powershell
# Windows PowerShell
py -3.12 --version
```

```bash
# macOS and Linux
python3.12 --version
```

Both should print `Python 3.12.x`.

---

## 2. Create and activate a virtual environment

A virtual environment (`.venv`) keeps this project's packages separate from other projects and from the system Python. Create it once, then activate it every time you open a new terminal to work on the project.

### Windows (PowerShell)

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
```

If PowerShell says that running scripts is disabled, allow local scripts for your user account once, then activate again:

```powershell
Set-ExecutionPolicy -ExecutionPolicy RemoteSigned -Scope CurrentUser
.\.venv\Scripts\Activate.ps1
```

This is the command recommended in the official [`venv` documentation](https://docs.python.org/3/library/venv.html).

### macOS and Linux (bash or zsh)

```bash
python3.12 -m venv .venv
source .venv/bin/activate
```

### Check that the environment is active

After activation your prompt starts with `(.venv)`. Inside the environment, `python` means the project's Python 3.12 on every operating system:

```bash
python --version
```

To leave the environment later, run `deactivate`.

### Upgrade pip

Upgrade pip inside the active environment before installing anything else:

```bash
python -m pip install --upgrade pip
```

Using `python -m pip` (rather than plain `pip`) guarantees that packages go into the active `.venv`.

> **Do not commit `.venv`.** It is large and specific to your computer. A `.gitignore` that excludes it is added in Stage 8; until then, do not run `git add .venv`.

---

## 3. Install the Python dependencies

The starter dependency list lives in [`requirements.txt`](../requirements.txt) in the repository root:

```text
pymupdf
pypdf
pdfplumber
reportlab
fpdf2
pandas
openpyxl
pytesseract
opencv-python
pdf2docx
Pillow
```

Install them with the virtual environment active:

```bash
python -m pip install -r requirements.txt
```

### Package names versus import names

The names in `requirements.txt` are the names on PyPI, which is what `pip` installs. In Python code, a few of them are imported under a different name:

| Install with pip | Import in Python | Notes |
|------------------|------------------|-------|
| `pymupdf` | `import pymupdf` | Older tutorials use `import fitz`. That legacy name still works, but current PyMuPDF releases show a deprecation warning for it, so prefer `import pymupdf` in new code. |
| `fpdf2` | `from fpdf import FPDF` | The import name is `fpdf`, not `fpdf2`. |
| `opencv-python` | `import cv2` | |
| `Pillow` | `from PIL import Image` | |
| `pdf2docx` | `from pdf2docx import Converter` | |

All other packages import under the same name they are installed with (for example `import pypdf`, `import pdfplumber`, `import pandas`).

### Why versions are not pinned yet

`requirements.txt` lists package names only, so you get the latest compatible releases. This keeps Stage 2 simple while the feature set is still changing. Versions will be pinned in a later stage, once the code works and the exact versions have been tested. Do not run `pip freeze > requirements.txt` at this stage, because it would overwrite the starter list with every indirect dependency on your machine.

### Licence note

PyMuPDF is available under the GNU AGPL or a commercial licence. That is normally fine for coursework, but keep it in mind if the project is later shared or reused outside the course.

---

## 4. Install the Tesseract OCR engine

`pytesseract` is only a **Python wrapper**. It runs the separate `tesseract` program and reads its output. Installing `pytesseract` with pip does **not** install Tesseract itself or any language data. You need to install:

1. **The Tesseract executable** (the `tesseract` program), and
2. **Language data** (`.traineddata` files), for example `eng` for English.

The official reference is the Tesseract project's [installation guide](https://github.com/tesseract-ocr/tessdoc/blob/main/Installation.md).

### Windows (UB Mannheim installer)

The Tesseract project does not publish an official Windows installer for current versions. Its documentation points Windows users to installers built and maintained by **Universitätsbibliothek (UB) Mannheim**, a third party.

1. Open the [UB Mannheim Tesseract page](https://github.com/UB-Mannheim/tesseract/wiki) and download the latest 64-bit installer (a file named like `tesseract-ocr-w64-setup-<version>.exe`).
2. Run the installer. On the components screen, you can select **additional language and script models** if you need languages other than English.
3. Note the install folder. It is usually `C:\Program Files\Tesseract-OCR`.

**Add Tesseract to PATH.** The current installer does not add Tesseract to your `PATH`, so add it yourself:

1. Press the Windows key, search for **"Edit the system environment variables"**, and open it.
2. Click **Environment Variables...**
3. Under **User variables**, select **Path**, click **Edit**, then **New**, and add your install folder, for example `C:\Program Files\Tesseract-OCR`.
4. Click **OK** on every window, then **close and reopen PowerShell** so it picks up the new `PATH`.

To add more languages later, re-run the installer and select them, or download a `.traineddata` file into the `tessdata` folder (for example `C:\Program Files\Tesseract-OCR\tessdata`). See UB Mannheim's page on [installing additional language and script models](https://github.com/UB-Mannheim/tesseract/wiki/Install-additional-language-and-script-models).

### Ubuntu / Debian (apt)

Tesseract is packaged by the Linux distributions themselves, so the version you get is maintained by Ubuntu or Debian and may be older than the newest upstream release. That is fine for this project.

```bash
sudo apt update
sudo apt install tesseract-ocr
```

This installs the engine with English (`eng`) and orientation detection (`osd`) data. Extra languages are separate packages named `tesseract-ocr-<langcode>`, for example:

```bash
sudo apt install tesseract-ocr-deu tesseract-ocr-fra
```

On Ubuntu, if `apt` cannot find the package, enable the `universe` repository as described in the [official installation guide](https://github.com/tesseract-ocr/tessdoc/blob/main/Installation.md).

### macOS (Homebrew)

The [Homebrew `tesseract` formula](https://formulae.brew.sh/formula/tesseract) is maintained by the Homebrew project. It includes English (`eng`) and `osd` data only.

```bash
brew install tesseract
```

For other languages, install the separate [`tesseract-lang`](https://formulae.brew.sh/formula/tesseract-lang) formula, which adds all supported language data:

```bash
brew install tesseract-lang
```

### Verify Tesseract

Run these in a **new** terminal on any operating system:

```bash
tesseract --version
tesseract --list-langs
```

`tesseract --version` should print a version line such as `tesseract 5.x.x`. `tesseract --list-langs` prints the folder it reads language data from and the installed languages, which should include at least `eng`.

---

## 5. Verify the whole environment

With the virtual environment active, run these checks from the repository root.

**1. Install (or re-install) the requirements:**

```bash
python -m pip install -r requirements.txt
```

**2. Check that installed packages have compatible dependencies:**

```bash
python -m pip check
```

Expected output: `No broken requirements found.`

**3. Check that every package imports:**

```bash
python -c "import pymupdf, pypdf, pdfplumber, reportlab, fpdf, pandas, openpyxl, pytesseract, cv2, pdf2docx, PIL; print('All imports OK')"
```

Expected output: `All imports OK`

You may also see `FutureWarning: The fitz API is deprecated ...` just before that line. It is expected and harmless: `pdf2docx` still uses PyMuPDF's legacy `fitz` name internally. The check has passed as long as `All imports OK` is printed.

**4. Check that Python can find Tesseract:**

```bash
python -c "import pytesseract; print(pytesseract.get_tesseract_version()); print(pytesseract.get_languages(config=''))"
```

Expected output: the Tesseract version, then a list of languages such as `['eng', 'osd']`.

These commands work as written in Windows PowerShell, macOS and Linux.

---

## 6. Troubleshooting

### `tesseract` is not recognized, or `TesseractNotFoundError`

The Tesseract program is not installed, or its folder is not on your `PATH`.

- Run `tesseract --version` in a **new** terminal. If it fails, re-check the installation steps for your operating system.
- **Windows:** confirm that the install folder (usually `C:\Program Files\Tesseract-OCR`) is in your user `Path`, then close and reopen PowerShell. For a quick test in the current window only, run:

  ```powershell
  $env:Path += ";C:\Program Files\Tesseract-OCR"
  tesseract --version
  ```

- As a last resort, the [pytesseract documentation](https://pypi.org/project/pytesseract/) shows how to point to the executable from Python by setting `pytesseract.pytesseract.tesseract_cmd` to its full path. Prefer fixing `PATH` so the code works on every machine.

### `python` or `py` is not recognized

- **Windows:** reinstall Python 3.12 and make sure the `py` launcher is installed, or use the Python install manager. Then open a new PowerShell window.
- **macOS and Linux:** use `python3.12` to create the environment. After activation, `python` points to the virtual environment.

### `ModuleNotFoundError: No module named ...`

The package is missing from the Python you are running.

- Check that the prompt shows `(.venv)`. If not, activate the environment again (section 2).
- Install the requirements again with `python -m pip install -r requirements.txt`.
- Make sure you import the right name: `fpdf`, not `fpdf2`; `cv2`, not `opencv`; `PIL`, not `Pillow`.
- If `import fitz` fails with `No module named 'frontend'`, an unrelated old package called `fitz` is installed. Fix it as the [PyMuPDF guide](https://pymupdf.readthedocs.io/en/latest/installation.html) recommends:

  ```bash
  python -m pip uninstall fitz
  python -m pip install --force-reinstall pymupdf
  ```

  Then use `import pymupdf` in your code.

### OCR language data is missing (`Failed loading language` or `Error opening data file`)

Tesseract is installed, but not the language you asked for.

- Run `tesseract --list-langs` to see which languages are installed.
- Install the missing language:
  - **Windows:** re-run the UB Mannheim installer and select the language, or copy its `.traineddata` file into the `tessdata` folder.
  - **Ubuntu/Debian:** `sudo apt install tesseract-ocr-<langcode>`, for example `tesseract-ocr-deu`.
  - **macOS:** `brew install tesseract-lang`.
- Language codes are three letters, such as `eng`, `deu` or `fra`, and are passed with `-l` (for example `tesseract page.png out -l eng`).

### PyMuPDF will not install on an older Linux system

PyMuPDF's Linux wheels are built for reasonably recent `glibc` versions. On an old Linux distribution, pip may find no compatible wheel and try (and fail) to build PyMuPDF from source.

- First upgrade pip with `python -m pip install --upgrade pip`, because old pip versions do not recognise newer wheel formats.
- If it still fails, the [PyMuPDF installation guide](https://pymupdf.readthedocs.io/en/latest/installation.html) says the options are to upgrade the Linux system or build PyMuPDF from source. For coursework, using a newer system (for example Ubuntu 24.04, or WSL on Windows) is usually the easiest fix.
- On Windows, if `import pymupdf` fails with `DLL load failed`, install the latest Microsoft Visual C++ Redistributable, as the same guide explains.

---

## Official references

- [Status of Python versions](https://devguide.python.org/versions/) (Python developer guide)
- [Python downloads](https://www.python.org/downloads/) and the [Python 3.12.10 release page](https://www.python.org/downloads/release/python-31210/)
- [`venv` documentation](https://docs.python.org/3/library/venv.html)
- [PyMuPDF installation guide](https://pymupdf.readthedocs.io/en/latest/installation.html)
- [Tesseract installation guide](https://github.com/tesseract-ocr/tessdoc/blob/main/Installation.md) (Tesseract project)
- [Tesseract at UB Mannheim](https://github.com/UB-Mannheim/tesseract/wiki) (third-party Windows installer)
- [Homebrew `tesseract` formula](https://formulae.brew.sh/formula/tesseract) and [`tesseract-lang` formula](https://formulae.brew.sh/formula/tesseract-lang)
- [pytesseract on PyPI](https://pypi.org/project/pytesseract/)
