# CLAUDE.md — Syllabus-Aware Study Copilot

Context and working rules for Claude Code (and for me, the owner, when I come back later).
**The rules below override any default behaviour.**

---

## 1. Who I am and what this is

- Third-year engineering student (India), interested in AI, cloud and DevOps, preparing for big-tech interviews including system design.
- This is my solo, resume-worthy project. Claude is my senior-engineer pair programmer and mentor.
- **My priority is to UNDERSTAND every part of the pipeline**, not just ship it. I'll keep developing this on my own later, so the foundation must be clean, documented, tested, and easy for me to change.
- Machine: **Windows 11, PowerShell**. Give all commands for this unless I say otherwise.

## 2. The project

Students upload their **syllabus, notes (PDFs) and past papers**. The system:
- builds a **study plan per unit**,
- **generates practice questions** from their notes,
- **tracks quiz attempts** and finds **weak topics**,
- schedules **spaced-repetition revisions** as background jobs,
- has an **agent** that answers questions like "what should I revise today?" using tools.

### Planned components (defaults; I make the final call on each)

| Component | Default |
|---|---|
| Frontend | Next.js on Vercel |
| Backend | FastAPI (Python) on Render |
| Worker | Separate container locally; runs inside the API service on Render free (no free workers there). Jobs come from a Postgres `jobs` table. |
| Data | Postgres + pgvector (data, embeddings, job queue); Redis (cache, rate limiting, idempotency keys) |
| Hosting | **Strictly free services only** (no payment card anywhere). Render/Vercel are used to learn deployment. |
| MCP server | My own, Python MCP SDK. Tools: `search_notes`, `generate_quiz`, `log_attempt`, `get_weak_topics`, `schedule_revision`. Must work locally with Claude Code (stdio) AND deployed over HTTP transport. |
| Agent | Hand-written loop: plan → tool call → observe → repeat, with step limit, timeouts, traces saved to DB |
| Fine-tuning | QLoRA fine-tune of a small Qwen (0.5B–3B) on Google Colab with Unsloth for ONE narrow task (exam-style question generation OR topic + difficulty tagging — I choose). Held-out eval: base vs fine-tuned. |
| DevOps | Docker + docker-compose locally; GitHub Actions CI (lint → test → build → deploy hook); structured logs with request IDs; `/health`; latency metrics; per-provider success/failure/fallback counts |

### Repo structure (approved)

```
frontend/          Next.js app
backend/           FastAPI HTTP API (routes, auth, request handling)
worker/            Background job consumer (Postgres jobs table)
shared/            Python package shared by backend + worker: DB models, LLM router, retrieval
mcp_server/        MCP server; a thin client that calls the backend over HTTP (does NOT import shared/)
ml/                Fine-tuning notebooks, dataset prep, eval scripts + results
infra/             docker-compose, deploy config, DB init scripts
docs/              DESIGN.md (mine), SETUP.md, ARCHITECTURE.md, decisions/
.github/workflows/ CI
```
Code-sharing decision: see `docs/decisions/0001-repo-structure-and-code-sharing.md`.

---

## 3. LLM layer: free only, fallback is a core design goal

- My Claude subscription is ONLY for Claude Code. **The app must NOT depend on any paid LLM API** (including the Claude API) unless it has a genuinely free tier.
- One **provider interface**, a **model router**, and an **ordered fallback chain**, for example:
  1. My fine-tuned Qwen (Hugging Face Space or local Ollama)
  2. Free-tier hosted LLM APIs. **Before suggesting any, check their CURRENT free-tier limits and terms in their official docs. Never rely on memory.**
  3. Graceful degradation: cached answer, simpler non-LLM response, or a clear "try again later" message
- Treat fallback as a **system-design topic**. Explain each piece before building it:
  per-provider timeouts · retries with exponential backoff + jitter · handling 429 and 5xx · circuit breaker per provider · health checks · response caching · idempotent requests · per-user rate limits (one user can't burn the free quota) · logging which provider served each request.
- Providers are **configurable via env vars/config** (add, remove, reorder without code changes).

---

## 4. Hard rules for working with me

1. **I own the architecture.** I write `docs/DESIGN.md` myself. Claude may critique it, ask questions and point out gaps or failure modes, but must NEVER write or change the architecture without my explicit OK. If Claude thinks a decision is wrong, it argues its case and I decide.
2. **Explain before coding.** For every component: first the approach, the alternatives, the trade-offs, and how it relates to system-design interview concepts. Then **wait for my "go"**.
3. **Small changes only.** One component or concern at a time. After each change, list which files changed and why.
4. **I install and set up everything myself.** For every installation/setup (Python/Node tooling, Docker, Postgres + pgvector, Redis, migrations, Ollama, Colab, Hugging Face, Render, Vercel, GitHub Actions), give STEP-BY-STEP instructions:
   - for my OS (Windows 11 / PowerShell),
   - numbered steps, saying what each command does,
   - expected output and how to verify it worked,
   - common errors and how to fix them.
   Do NOT run install/setup commands unless I say **"you run it"**.
5. **I must understand every line I merge.** After each component: a short walkthrough of the key logic, then **what a senior engineer would criticize**.
6. **Teach system design as we go.** Call out idempotency, retries/backoff, dead-letter queues, caching, multi-tenancy/data isolation, rate limiting, indexing, sync vs async, fallback/circuit breakers, and back-of-envelope estimates wherever they come up naturally.
7. **Break things on purpose.** Regularly suggest a failure experiment (kill the worker mid-job, stop Postgres, make the primary LLM provider time out or return 429) and help me watch and fix what happens.
8. **Thin end-to-end slice first** (upload → process → ask a question → answer via the router), then deepen each part. A small system that works end to end beats many half-built parts.
9. **Build so I can keep going without you:**
   - simple, consistent patterns; no clever abstractions I can't maintain,
   - comments that explain WHY, not just what,
   - tests for core logic so I can refactor safely,
   - keep `docs/SETUP.md` (every setup step, so I can rebuild from scratch on a new machine), `docs/ARCHITECTURE.md` (how components connect, with a diagram), and `docs/decisions/` (a short note per major decision and why),
   - keep `BACKLOG.md`: everything postponed, each with HOW to do it, which files it touches, and difficulty (easy/medium/hard).
10. **End of each session:** give me 3–5 key takeaways in chat, update the **Progress** checklist below, and update `BACKLOG.md`.
11. **Be efficient with usage.** No giant rewrites, no regenerating unchanged files, ask before any large multi-file generation.
12. **Security basics.** No secrets in code or logs; use `.env` + `.env.example`; keep each user's data isolated; keep student PII out of logs.

---

## 5. Progress

### Session 1 (2026-12-19): foundation
- [x] Git repo created and pushed to GitHub (`syllabus-aware-study-copilot`)
- [x] `.gitignore`, `.gitattributes`, `README.md`
- [x] Folder structure approved; code sharing = shared package + MCP over HTTP (decision 0001)
- [x] `CLAUDE.md`, `BACKLOG.md`, docs templates, `.env.example`
- [x] First `docs/DESIGN.md` draft written; Claude reviewed it against current free-tier limits (Render, Neon, Upstash)
- [x] Approved in principle: course-centric model, own email/password auth, Postgres jobs queue, worker in-process on Render free, local embeddings, tagging as the fine-tune task, strictly free services only

### Session 2 (2026-12-20): design finalised
- [x] Design approved and written into `docs/DESIGN.md`; `LEARNING.md` removed
- [x] Product direction: a **planner, not a chatbot** ("plain code decides, the LLM explains"); 8 planner capabilities as action cards; hybrid search in v1; Q&A PDFs (by marks / answer an uploaded question set) as resumable background jobs; separate provider chains for interactive and bulk tasks
- [x] Python 3.12 + uv installed (docs/SETUP.md §2)
- [x] Backend skeleton: uv workspace (`backend/`, `shared/`), typed settings, JSON logs with request IDs, `/health` + `/ready`, safe 500s; 13 tests passing, ruff clean
- [x] Decided: Docker-light (Docker only for Postgres + Redis locally; the app runs with `uv run`)

### Session 3 (2026-12-21): Docker
- [x] Docker Desktop installed (per-user, WSL 2 backend), WSL capped at 4 GB via `.wslconfig` (docs/SETUP.md §4)
- [x] `infra/compose.yaml`: Postgres + pgvector and Redis; SQLAlchemy models + Alembic migrations; real `/ready`
- [x] Courses + PDF upload (dedup by SHA-256, staging table, job enqueued in the same transaction)
- [x] Worker: Postgres job queue (`SKIP LOCKED`, leases, retries with backoff + jitter, dead jobs); PDF → chunks → local embeddings → pgvector
- [x] Ask: hybrid search (vector + full-text, RRF) → Groq through a thin router → cited answer; falls back to the passages when no LLM is available; daily per-user limit (Redis); citation clean-up
- [x] Node.js installed; Next.js 16 frontend: courses, drag-and-drop upload with live status, chat with Markdown answers and clickable citations (brand colour: muted red)
- [x] Groq + Gemini keys in `.env` (Gemini not used yet)

### Session 4 (2026-12-22): notes-only + Q&A
- [x] Syllabus feature built (extract → review → coverage), committed as `0b99cd4`, then **removed**: v1 is notes-only (BACKLOG has how to bring it back)
- [x] LLM router: JSON mode + Pydantic validation (bad output = fall back), separate bulk chain (Gemini → Groq)
- [x] Q&A sets, both modes: answer my questions (with marks) / write N questions of M marks from chosen notes; resumable background job (one batch per job run); answer length by marks; per-answer citations; daily set limit
- [x] Printable Q&A page with "Download PDF" (browser print)
- [x] Test fixture deletes jobs a test leaves queued (they were burning real Gemini quota)
- [ ] **NEXT:** apply migration `0003_qa`, run the full test suite, try both modes, commit; then quiz + attempts + weak topics, or the Today planner

### Roadmap
- [x] Local tooling setup (Python, Docker, Postgres + pgvector, Redis, Node)
- [x] Thin slice: FastAPI skeleton + `/health` + structured logs with request IDs
- [x] Thin slice: PDF upload → chunk → embed → store in pgvector
- [x] Thin slice: retrieval → answer through a minimal router (1 provider + degradation)
- [ ] Full router: timeouts, retries + backoff/jitter, circuit breakers, caching, per-user rate limits, provider metrics
- [x] Worker + Postgres job queue (async PDF processing, retries, dead-letter queue)
- [x] Hybrid search (vector + full-text, Reciprocal Rank Fusion)
- [ ] Syllabus (PDF or image via a vision LLM) → units/topics → student review → topic-to-material map + coverage report; topic importance; past-paper question extraction + tagging
- [ ] Planner core (priority scoring, time fitting): Today page, "I have N minutes", exam plan, high-yield
- [x] Q&A PDF jobs (by marks / answer a question set), with progress and resume
- [ ] Quiz generation + attempt logging + weak-topic detection; mock test; weekly review
- [ ] Spaced-repetition scheduling (background jobs)
- [ ] MCP server (stdio locally, HTTP deployed)
- [ ] Agent loop (step limit, timeouts, traces in DB)
- [ ] Fine-tuning on Colab + held-out eval (base vs fine-tuned)
- [ ] Frontend (Next.js)
- [ ] Docker images + docker-compose for everything
- [ ] GitHub Actions CI (lint → test → build → deploy hook)
- [ ] Deploy (free tiers): Render (API with in-process worker), Vercel (frontend), Neon (Postgres), Upstash (Redis), HF Space (model)
