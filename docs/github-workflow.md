# GitHub workflow guide (Stage 8)

How to keep this project in Git and on GitHub without losing work. It is written for a student who is comfortable running commands but new to Git. It does not repeat the other docs: for installing Python and the packages see [environment-setup.md](environment-setup.md), for running the tests see [test-plan.md](test-plan.md), and for what the toolkit does see [usage.md](usage.md).

**Conventions in this guide**

- Commands run in a terminal (macOS/Linux shell, or Windows PowerShell) **from the repository root**, the folder that contains `requirements.txt`.
- The default branch of this repository is `main`, and the remote is called `origin`.
- Anything in `<angle brackets>` is a placeholder you replace (for example `<your-folder>`). No real tokens, passwords or personal paths belong in this file or in the repository.
- Each section says whether it is for a **new** repository, an **existing clone**, or both.

## Contents

1. [Which situation are you in?](#1-which-situation-are-you-in)
2. [Repository setup](#2-repository-setup)
3. [What `.gitignore` does here](#3-what-gitignore-does-here)
4. [Commit message convention](#4-commit-message-convention)
5. [Branching and pull requests](#5-branching-and-pull-requests)
6. [Suggested commit sequences](#6-suggested-commit-sequences)
7. [Everyday commands](#7-everyday-commands)
8. [Things to avoid](#8-things-to-avoid)
9. [Troubleshooting](#9-troubleshooting)

---

## 1. Which situation are you in?

Run this in your project folder:

```bash
git status
```

| What you see | Meaning | Go to |
|---|---|---|
| `fatal: not a git repository` | The folder is just files. It has no Git history and no link to GitHub. | [2B](#2b-a-folder-that-is-not-a-git-repository-yet) |
| `On branch main` and `Your branch is up to date with 'origin/main'` | It is already a clone of the GitHub repository. Do **not** run `git init`. | [2C](#2c-you-already-have-a-clone) |
| `On branch ...` but no `origin` in `git remote -v` | A local repository that is not connected to GitHub yet. | [2A](#2a-brand-new-project-with-no-github-repository-yet) |

**This project's real history.** The repository `pdf-wrangling-toolkit` already exists on GitHub and holds the work of Stages 1 to 7 on `main`. Those stages were committed straight to `main`, which is fine for a solo lab but is not the habit to keep (see [section 5](#5-branching-and-pull-requests)). The folder you copied the project into on your computer may be a plain copy **without** a `.git` folder. If so you are in situation 2B, and the safest fix is described there.

## 2. Repository setup

### 2A. Brand-new project with no GitHub repository yet

Use `git init` **only** for a folder that has never been a Git repository. It creates a hidden `.git` folder that stores history.

```bash
git init -b main                      # create the repository, first branch called main
git add .gitignore                    # see section 3 first
git commit -m "chore: add .gitignore"
```

Then create an **empty** repository on github.com (no README, no license, so there is nothing to merge), copy its URL, and connect it:

```bash
git remote add origin <repository-url>
git remote -v                         # check the URL looks right
git push -u origin main               # first push; -u remembers origin/main
```

Running `git init` inside a folder that is already a repository does not erase it, but it is a sign you are in the wrong place; run `git status` first.

### 2B. A folder that is not a Git repository yet (but the GitHub repository already exists)

This is the case when your project folder is a plain copy of files and the repository already has commits on GitHub. **Do not** run `git init` and then `git push`. The new local history would have nothing in common with GitHub's, the push would be rejected, and the "fix" people find online (force-pushing) can destroy the history on GitHub.

**Safest method: make a fresh clone, then compare.** Nothing in your existing folder is touched.

```bash
cd <folder-that-contains-your-project-folder>
git clone <repository-url> pdf-wrangling-toolkit-clone
```

Now compare your plain copy with the clone and decide file by file what to bring across:

```bash
# macOS / Linux
diff -rq <your-plain-copy> pdf-wrangling-toolkit-clone --exclude=.git
# Windows PowerShell: use a folder-compare tool such as VS Code ("Compare Selected")
# or: Compare-Object (Get-ChildItem -Recurse -File <your-plain-copy>).Name (Get-ChildItem -Recurse -File pdf-wrangling-toolkit-clone).Name
```

- Files that are identical need no action.
- Files that differ: open both and keep the version you want. If unsure, keep a backup copy of your folder first.
- Then work inside `pdf-wrangling-toolkit-clone` from now on. Rename or archive the plain copy once you are happy; do not delete it until you are sure nothing is missing.

**Alternative: turn the existing folder into a clone in place** (for people comfortable with Git). It never changes your files, but read each step:

```bash
git init -b main
git remote add origin <repository-url>
git fetch origin                      # downloads history only, changes no files
git reset origin/main                 # moves the local branch pointer; keeps your files exactly as they are
git status                            # now lists exactly what differs from GitHub
```

`git reset` here is the default "mixed" reset, which does **not** touch your files. Never add `--hard` to it: that would overwrite your files with GitHub's. After `git status` you can review each change with `git diff <file>` and commit only what is intended. If anything looks wrong, stop and use the fresh-clone method instead.

### 2C. You already have a clone

You are set up. Never run `git init` or `git clone` again inside it. Useful checks:

```bash
git remote -v                         # origin should point to your repository
git branch -vv                        # which branch you are on and what it tracks
git log --oneline -5                  # most recent commits
```

After cloning on a new computer you still need the Python setup from [environment-setup.md](environment-setup.md): the virtual environment `.venv/` is not part of the repository (it is ignored), so you create it again on each machine.

## 3. What `.gitignore` does here

The repository's [`.gitignore`](../.gitignore) lists files Git should not track. It exists so that `git status` stays readable and so private or re-creatable files never reach GitHub. Main groups, in the order they appear in the file:

| Group | Examples | Why |
|---|---|---|
| Virtual environments | `.venv/` | Large, machine-specific, rebuilt from `requirements.txt` |
| Python caches | `__pycache__/`, `*.pyc` | Created automatically on every run |
| Build artifacts | `build/`, `dist/`, `*.egg-info/` | For when packaging is added later |
| Test and tool caches | `.pytest_cache/`, `.coverage`, `htmlcov/`, `.mypy_cache/` | Output of `python -m pytest` and other tools |
| Local environment and secrets | `.env`, `.env.*`, `*.pem`, `*.key`, `credentials.*` | Never commit passwords or tokens (`.env.example` is allowed) |
| Generated outputs | `examples/output/`, `scratch/`, `output/`, and PDFs, Office files, images and text files directly in the repository root | Results of running the quick-start and tour commands |
| Local RAG indexes | `.rag/`, `rag-index*/`, `my-index/` | They contain the full text of your documents ([rag-guide.md](rag-guide.md)) |
| Editor and OS clutter | `.vscode/`, `.idea/`, `.DS_Store`, `Thumbs.db` | Personal to your machine |

**What is deliberately not ignored:** all source code under `src/`, all tests, everything in `docs/`, `examples/*.json` and `examples/stage3_feature_tour.py`, `requirements*.txt`, `pytest.ini`, and the `tests/samples/` folder. The test suite builds its sample PDFs on the fly (see [test-plan.md](test-plan.md#2-test-data-generated-never-committed)), so no PDF is committed today. If you later decide a small PDF is an **intentional fixture**, put it in `tests/samples/` and add it with `git add tests/samples/<name>.pdf`; it is not matched by any rule.

Two things to know:

- **Ignoring only affects untracked files.** If a file was committed earlier, adding it to `.gitignore` does not remove it from Git. Ask for help before using `git rm --cached`.
- **Your own PDFs are private by default only in the places above.** If you keep real documents (contracts, invoices, ID scans) inside the project folder, put them in `scratch/` or `output/`, or outside the repository entirely. Always glance at `git status` before `git add`.

Check why a file is or is not ignored:

```bash
git check-ignore -v scratch/report.pdf    # prints the matching rule, or nothing if not ignored
git status --ignored                      # lists ignored files too
```

## 4. Commit message convention

Use a lightweight form of [Conventional Commits](https://www.conventionalcommits.org/): a short prefix, a colon, then a summary in the imperative mood ("add", not "added").

```
<type>(<optional scope>): <summary of the change>
```

| Type | Use for | Example for this project |
|---|---|---|
| `feat` | A new capability | `feat(pages): add crop command with per-side margins` |
| `fix` | A bug fix | `fix(extraction): detect wrong password in extract_tables` |
| `docs` | Documentation only | `docs: add GitHub workflow guide` |
| `test` | Adding or changing tests | `test(ocr): skip engine tests when Tesseract is missing` |
| `refactor` | Restructuring without changing behaviour | `refactor(cli): share page-range parsing between commands` |
| `chore` | Housekeeping, config, ignore files | `chore: add .gitignore` |

Useful scopes match the package folders: `extraction`, `pages`, `generation`, `conversion`, `security`, `ocr`, `intelligence`, `rag`, `cli`. Scopes are optional; this repository's earlier commits use the type without a scope, and both styles are fine if you stay consistent.

Guidelines:

- Keep the first line to about 70 characters, no full stop.
- One logical change per commit. "Add .gitignore" and "add a feature" are two commits.
- If the reason is not obvious, add a blank line and a few sentences of explanation (the *why*, not a list of files).
- Run `python -m pytest` before committing code changes; the commit should leave the tests passing.

## 5. Branching and pull requests

**Idea:** `main` always works. You do new work on a short-lived branch, then bring it into `main` through a pull request (PR) on GitHub, where you can read the diff once more before it lands.

Branch names: a type and a few words, lower case, hyphens.

```
feat/pdf-redaction        fix/crop-margin-check        docs/usage-troubleshooting
```

The workflow, step by step (in an existing clone):

```bash
# 1. Start from an up-to-date main
git switch main
git pull

# 2. Create and switch to a branch
git switch -c feat/<short-description>

# 3. Work, then review and stage only what belongs together
git status
git diff
git add <file-or-folder> <another-file>
git commit -m "feat(pages): <summary>"

# 4. Publish the branch (first push; -u links it to GitHub)
git push -u origin feat/<short-description>
```

5. On github.com open the **pull request** that GitHub offers for the pushed branch. Base: `main`. Compare: your branch. Write a sentence or two on what changed and how you tested it, and read the "Files changed" tab.
6. When the checks and your own review look fine, press **Merge pull request** (or **Squash and merge**, which turns the branch into one tidy commit on `main`; a good default for small branches).
7. Back in your terminal, update `main`:

```bash
git switch main
git pull
```

Notes:

- Keep branches small and short-lived; merge often so they do not drift far from `main`.
- You can keep working on the same branch after pushing: commit, then `git push` (no `-u` needed again), and the PR updates itself.
- A merged branch can simply be left alone. GitHub offers a "Delete branch" button after merging; it is optional housekeeping, not a required step.
- Optional protection for `main`: in the repository's **Settings, Branches**, add a rule that requires a pull request before merging. This stops accidental direct pushes to `main`, including your own.

## 6. Suggested commit sequences

### 6.1 What the repository already contains

`main` already has eight commits, one per stage, so there are no "first commits" left to make for the existing code. For reference they are, oldest first: Stage 1 plan and folder skeleton, Stage 2 environment guide and requirements, Stage 3 feature modules, Stage 4 command-line interface, Stage 5 pytest suite, Stage 6 optional RAG, a password-detection fix, and Stage 7 documentation. See them with `git log --oneline`.

### 6.2 Adding this stage (`.gitignore` and this guide)

Do this on a branch, as in section 5. These are suggestions; nothing here has been committed for you.

```bash
git switch main && git pull
git switch -c docs/github-workflow

git add .gitignore
git commit -m "chore: add .gitignore for Python, caches, outputs and secrets"

git add docs/github-workflow.md README.md
git commit -m "docs: add GitHub workflow guide and link it from the README"

git push -u origin docs/github-workflow
```

### 6.3 If you had to rebuild the history from scratch

Only for a brand-new repository (case 2A), not for this one. Group files by purpose, so each commit tells one story and the tests pass at the end:

1. `chore: add .gitignore`
2. `docs: add project plan and README` (`README.md`, `docs/project-plan.md`)
3. `docs: add environment setup guide and requirements` (`docs/environment-setup.md`, `requirements.txt`)
4. `feat: add core package, exceptions and shared helpers` (`src/pdf_toolkit/__init__.py`, `_common.py`, `exceptions.py`)
5. `feat: add extraction, pages, generation, conversion, security, ocr and intelligence modules` (one commit per folder under `src/pdf_toolkit/` if you prefer smaller steps)
6. `feat: add command-line interface` (`cli.py`, `__main__.py`, `examples/*.json`)
7. `test: add pytest suite and test plan` (`tests/`, `pytest.ini`, `requirements-dev.txt`, `docs/test-plan.md`)
8. `docs: add usage guide and remaining documentation`

## 7. Everyday commands

| Task | Command | Notes |
|---|---|---|
| See what changed | `git status` | Run it often, before every `git add` |
| See the actual edits | `git diff` | Unstaged changes. `git diff --staged` shows what the next commit contains |
| Recent history | `git log --oneline -10` | |
| List branches | `git branch -vv` | `*` marks the current one |
| Create and switch to a branch | `git switch -c <branch-name>` | New branch from where you are now |
| Switch to an existing branch | `git switch <branch-name>` | Commit or stash changes first if Git refuses |
| Stage selected files | `git add <file> <folder>/` | Prefer this to `git add .` so you choose what is committed |
| Stage parts of a file | `git add -p <file>` | Answer `y`/`n` for each change |
| Unstage a file | `git restore --staged <file>` | Keeps your edits |
| Commit | `git commit -m "feat: <summary>"` | |
| Download without changing your files | `git fetch` | Safe at any time |
| Download and update your current branch | `git pull` | Run on a clean working tree |
| Publish a new branch | `git push -u origin <branch-name>` | First push of that branch |
| Publish later commits | `git push` | After the first push |
| Check that tests still pass | `python -m pytest` | See [test-plan.md](test-plan.md) |

## 8. Things to avoid

- **Do not** use `git push --force` (or `-f`) as a routine fix. It can erase other people's or your own commits on GitHub. If a push is rejected, run `git pull`, read the message, and ask for help if it mentions conflicts.
- **Do not** use `git reset --hard` or `git clean -fd` unless you have checked with `git status` and are sure you can lose the listed changes.
- **Do not** run `git init` in a folder that already has a `.git` folder, or in a clone.
- **Do not** commit passwords, API keys, `.env` files, or real documents. If a secret is committed by mistake, treat it as leaked: change it at its source first, then ask for help cleaning history.
- **Do not** commit large generated files (output PDFs, indexes, `.venv/`). They are covered by `.gitignore`; a file that was already committed still needs removing deliberately.
- Delete branches only when you are done with them and the work is merged; it is never a required step.

## 9. Troubleshooting

| Problem | Likely cause and fix |
|---|---|
| `fatal: not a git repository` | You are in the wrong folder, or the folder has no `.git` (section 2B). Check with `pwd` (macOS/Linux) or `Get-Location` (PowerShell). |
| `git push` says `rejected ... fetch first` or `non-fast-forward` | GitHub has commits you do not. Run `git pull`, then push again. Do not force. |
| `refusing to merge unrelated histories` | You ran `git init` in a plain copy (case 2B) and are now combining it with GitHub's history. Stop and use a fresh clone instead. |
| A file you expected is missing from `git status` | It matches a `.gitignore` rule. `git check-ignore -v <file>` shows which one. Move it, or add an exception line such as `!path/to/file`. |
| `__pycache__` or `.venv` shows as untracked | The `.gitignore` is missing or was not saved at the repository root. |
| `Author identity unknown` on commit | Set your name and email once: `git config --global user.name "<Your Name>"` and `git config --global user.email "<your-email>"`. |
| Authentication fails when pushing over HTTPS | GitHub no longer accepts account passwords on the command line. Sign in through Git Credential Manager (installed with Git for Windows), or use the GitHub CLI `gh auth login`. Never paste a token into a file in this repository. |
| `Please commit your changes or stash them before you switch branches` | You have uncommitted edits that conflict. Commit them on the current branch, or run `git stash`, switch, and `git stash pop` later. |
