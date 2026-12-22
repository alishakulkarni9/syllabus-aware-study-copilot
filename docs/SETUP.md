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

## 3. Node.js + the frontend ✅
1. Install the **LTS** Windows installer (`.msi`) from https://nodejs.org. Accept the defaults, but untick "Automatically install the necessary tools" (Chocolatey).
2. In a **new** PowerShell window: `node -v` (v24+ or v26+) and `npm -v`.
3. The app in `frontend/` was created with:
   ```powershell
   npx create-next-app@latest frontend --ts --tailwind --eslint --app --src-dir --import-alias "@/*" --use-npm --yes
   ```
   On a new machine, skip this and run `npm install` inside `frontend/` instead.
4. Run it (the backend must be running too, see §8):
   ```powershell
   cd frontend
   npm run dev        # http://localhost:3000
   ```
   The browser calls `/backend/...` on port 3000, and Next.js forwards those calls to FastAPI on port 8000 (`frontend/next.config.ts`). To point it somewhere else, set `BACKEND_URL`.

| Problem | Fix |
|---|---|
| `npx.ps1 cannot be loaded because running scripts is disabled` | `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned`, then answer `Y` |
| `node` is not recognized | Close every terminal (VS Code too) and open a new one |
| The page says "Can't reach the server" or shows a 500 | The API (uvicorn) isn't running on port 8000 |

## 4. Docker Desktop ✅

Docker only runs **Postgres + pgvector and Redis** locally; the app itself runs with `uv run` ("Docker-light"). Docker Desktop is free for personal and educational use.

**Prerequisites:** virtualization enabled (Task Manager → Performance → CPU) and WSL 2 (`wsl --status` shows `Default Version: 2`).

### Steps
1. **Cap WSL's memory.** WSL 2 is one VM shared by Ubuntu and Docker; by default it can use half your RAM.
   ```powershell
   notepad "$env:USERPROFILE\.wslconfig"
   ```
   Paste in the following and save. It must be named `.wslconfig`, not `.wslconfig.txt`.
   ```ini
   [wsl2]
   memory=4GB
   processors=4
   swap=2GB
   ```
   Then restart the WSL VM so the limit applies. Nothing is deleted.
   ```powershell
   wsl --shutdown
   ```
   (In cmd, use `%USERPROFILE%` instead of `$env:USERPROFILE`.)
2. Update WSL: `wsl --update`
3. Download **Docker Desktop for Windows – x86_64** from docs.docker.com and run the installer. Choose **Per-user installation** and the **WSL 2** backend (not Docker VMM: a per-user VMM install needs Windows Hypervisor Platform enabled by an admin, and `.wslconfig` doesn't apply to it).
4. Open Docker Desktop, accept the agreement, skip sign-in, and wait for **"Engine running"**.
5. Settings → General → turn **off** "Start Docker Desktop when you sign in". Start it only when coding; quit it from the tray when done.

### Verify (in a NEW PowerShell window)
```powershell
docker --version                          # Docker version 29.x (tested: 29.10.2)
docker compose version                    # Docker Compose version v5.x (tested: v5.8.1)
docker run --rm hello-world               # prints "Hello from Docker!"
docker info --format "{{.MemTotal}}"      # about 4000000000 (the .wslconfig cap)
```

### Common errors
| Error | Fix |
|---|---|
| `docker` is not recognized | The terminal was opened before the install. Open a new one. |
| `error during connect … docker_engine` | Docker Desktop isn't running. Open it and wait for "Engine running". |
| Stuck on "Starting…" | Quit Docker from the tray → `wsl --shutdown` → open Docker again |
| "WSL update required" | `wsl --update`, then restart Docker Desktop |
| `hello-world` times out | Turn off VPN or proxy, or try another network |
| MemTotal is about 8 GB | The file was saved as `.wslconfig.txt`: `Rename-Item "$env:USERPROFILE\.wslconfig.txt" ".wslconfig"`, then `wsl --shutdown` and restart Docker |
| Notepad says "invalid file name" | You're in cmd: use `%USERPROFILE%`, or switch to PowerShell |

## 5. Postgres + pgvector and Redis (Docker) ✅

Both run from `infra/compose.yaml`. Docker Desktop must show **Engine running** first.

```powershell
docker compose -f infra/compose.yaml up -d      # start both in the background
docker compose -f infra/compose.yaml ps         # both should be "Up … (healthy)"
docker compose -f infra/compose.yaml down       # stop (data kept in the pgdata volume)
docker compose -f infra/compose.yaml down -v    # stop AND delete all data
```

### Verify
```powershell
docker compose -f infra/compose.yaml exec postgres psql -U studycopilot -d studycopilot -c "SELECT name, default_version FROM pg_available_extensions WHERE name = 'vector';"
# → vector | 1.0.0
docker compose -f infra/compose.yaml exec redis redis-cli ping
# → PONG
```

### Common errors
| Error | Fix |
|---|---|
| `failed to connect to the docker API … dockerDesktopLinuxEngine` | The engine isn't running yet. Wait for "Engine running" in Docker Desktop. |
| `port is already allocated` (5432) | A Windows Postgres is running. Stop it in Services, or map `127.0.0.1:5433:5432` and use port 5433 in `.env`. |
| `no configuration file provided` | Run from the repo root and include `-f infra/compose.yaml` |

## 6. Environment variables (`.env`)
```powershell
Copy-Item .env.example .env
```
The local `DATABASE_URL` and `REDIS_URL` in `.env.example` already match `infra/compose.yaml`. API keys are filled in when each provider is added.

## 7. Database migrations (Alembic)
Run from the repo root, with Postgres running:
```powershell
uv run alembic upgrade head    # apply all migrations
uv run alembic current         # show which migration the DB is at
```
Expected: one `Running upgrade` log line per migration not yet applied (`-> 0001`, `0001 -> 0002`, `0002 -> 0003`), then `uv run alembic current` prints the newest one with `(head)`, e.g. `0003 (head)`.

Run `upgrade head` again whenever a new file appears in `shared/migrations/versions/`. It only applies the ones the database doesn't have yet, so running it twice is harmless.

## 8. Groq API key and running the app

**Groq key (free, no payment card).** Check the current free limits at https://console.groq.com/docs/rate-limits before relying on them.
1. Sign up at https://console.groq.com (Google or GitHub login works).
2. Go to **API Keys → Create API Key**, name it `studycopilot-local`, and copy it. It's shown only once.
3. Open `.env` and set `GROQ_API_KEY=<the key>`. Put it only in `.env`: never in code, chat, or a commit.
4. Go to **Models** in the console and check that the id in `GROQ_MODEL` (default `openai/gpt-oss-20b`) is listed. If it isn't, pick another listed chat model and update `.env`.
5. Check that it works: start the API (below) and look for **no** `llm_provider_skipped` warning in its first log lines.

**Run the app (two terminals, both at the repo root, Docker's Postgres + Redis running):**
```powershell
uv run uvicorn api.main:create_app --factory --reload   # terminal 1: the API on http://127.0.0.1:8000
uv run python -m worker                                 # terminal 2: processes uploaded PDFs
```
Open http://127.0.0.1:8000/docs to try the endpoints. The first `/ask` takes a few seconds longer because it loads the embedding model (downloaded once into `.cache/models`).

| Problem | Fix |
|---|---|
| Answers always say "The AI is unavailable right now" | Look at the API log for `llm_call_failed`. `HTTP 401` = wrong key; `HTTP 400` or `404` = wrong `GROQ_MODEL`; `HTTP 429` = free quota used up, wait and retry |
| `llm_provider_skipped` with `"why": "no key"` | `GROQ_API_KEY` is empty in `.env`, or the API was started from a folder other than the repo root |
| A document stays `queued` | The worker isn't running (terminal 2) |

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
