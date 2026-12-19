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

## 2. Python tooling
_(to do)_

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
