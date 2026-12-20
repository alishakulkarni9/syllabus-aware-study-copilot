# SETUP.md

Every setup step, written so I can rebuild this project from scratch on a new machine.
**Target machine:** Windows 11, PowerShell.

**Format for each section:** numbered steps (what each command does) → how to verify → common errors.

---

## 1. Git and GitHub ✅

### Steps
1. Install Git for Windows, which includes Git Credential Manager. Verify it with `git --version`.
2. Set your identity. Use your GitHub email or GitHub's no-reply address.
   ```powershell
   git config --global user.name "Your Name"
   git config --global user.email "your-github-email"
   ```
3. Set the defaults: branch name `main`, no automatic line-ending conversion (`.gitattributes` handles it), and VS Code as the editor.
   ```powershell
   git config --global init.defaultBranch main
   git config --global core.autocrlf false
   git config --global core.editor "code --wait"
   ```
4. Clone the repo, which is how you get the project on a new machine:
   ```powershell
   git clone https://github.com/<username>/syllabus-aware-study-copilot.git
   ```

### Verify
- `git config --global --list` shows the settings above.
- `git remote -v` shows `origin` pointing to your GitHub repo.
- `git check-ignore -v .env` prints a matching rule, which means `.env` will never be committed.

### Common errors
| Error | Fix |
|---|---|
| `Author identity unknown` | Do step 2. |
| `remote origin already exists` / wrong URL | `git remote set-url origin <correct-url>` |
| `rejected … (fetch first)` on the first push | The GitHub repo wasn't empty. Pull with `--allow-unrelated-histories`, or recreate the repo empty. |
| `LF will be replaced by CRLF` | Set `core.autocrlf false`, then run `git add --renormalize .` |

---

## 2. Python 3.12 + uv ✅

**uv** installs Python, creates the `.venv`, installs packages and pins exact versions in `uv.lock`. It replaces pip, venv and pyenv. A normal `.venv` is still used underneath.

### Steps
1. *(Optional)* Check any existing Python with `python --version`. It doesn't matter for this project, because uv manages its own Python.
2. Install uv. `irm` downloads the official script, `iex` runs it, and `ByPass` applies to this one command only:
   ```powershell
   powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 | iex"
   ```
3. **Close and reopen the terminal**, because PATH changes only apply to new terminals.
4. Install Python 3.12, managed by uv, and confirm where it is:
   ```powershell
   uv python install 3.12
   uv python find 3.12
   ```
5. VS Code extensions: **Python** (Microsoft) and **Ruff** (Astral).

### Verify
- `uv --version` prints `uv 0.x.y …` (tested with 0.14.0).
- `uv python find 3.12` prints a path ending in `python.exe` (under `%APPDATA%\uv\python\`).

### Common errors
| Error | Fix |
|---|---|
| `uv` is not recognized | Close all terminals or restart VS Code. Check that `.local\bin` is in PATH: `$env:Path -split ';' \| Select-String local` |
| `running scripts is disabled` | Copy the whole command, including `-ExecutionPolicy ByPass` |
| Download blocked | Download `uv.exe` from uv's GitHub Releases into `%USERPROFILE%\.local\bin` |
| Antivirus quarantines `uv.exe` | Restore it in Windows Security → Protection history |
| `python` opens the Microsoft Store | Harmless (we use `uv run python`). Turn off the alias in Settings → Apps → Advanced app settings → App execution aliases. |

## 3. Node.js tooling
_(to do)_

## 4. Docker Desktop
_(to do)_

## 5. Postgres + pgvector
_(to do)_

## 6. Redis
_(to do)_

## 7. Environment variables (`.env`)
_(to do)_

## 8. Database migrations
_(to do)_

## 9. Ollama (local model)
_(to do)_

## 10. Google Colab + Hugging Face (fine-tuning)
_(to do)_

## 11. Render (backend + worker)
_(to do)_

## 12. Vercel (frontend)
_(to do)_

## 13. GitHub Actions (CI)
_(to do)_
