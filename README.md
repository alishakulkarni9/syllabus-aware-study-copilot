# Syllabus-Aware Study Copilot

> AI study copilot that turns your syllabus, notes and past papers into unit-wise study plans, exam-style quizzes and spaced-repetition revisions. RAG over notes (pgvector), a tool-using agent on a custom MCP server, a QLoRA fine-tuned Qwen, and a free-tier LLM router with fallback and circuit breakers.

🚧 **Status: early development.** This README describes what's planned. The [Progress](#progress) section shows what actually works today.

---

## What it does

Students upload their **syllabus**, **notes (PDFs)** and **past papers**. The copilot then:

- 📚 **Builds a study plan** for each unit of the syllabus
- 📝 **Generates practice questions** from the student's own notes
- 📊 **Tracks quiz attempts** and finds **weak topics**
- 🔁 **Schedules spaced-repetition revisions** as background jobs
- 🤖 **Answers questions** like *"What should I revise today?"* through an agent that calls tools

## Planned tech stack

| Layer | Technology |
|---|---|
| Frontend | Next.js (Vercel) |
| Backend API | FastAPI, Python (Render) |
| Background jobs | Worker consuming a Postgres job queue (separate container locally) |
| Data | PostgreSQL + pgvector (data, embeddings, jobs), Redis (cache, rate limiting) |
| Agent tools | Custom MCP server (Python MCP SDK), usable over stdio locally and over HTTP when deployed |
| Agent | Hand-written agent loop (plan → tool call → observe → repeat) with step limits, timeouts and traces saved to the DB |
| Fine-tuning | QLoRA on a small Qwen model (0.5B–3B) with Unsloth on Google Colab, evaluated against the base model on a held-out set |
| DevOps | Docker, docker-compose, GitHub Actions CI, structured logs with request IDs, health checks, metrics |

## Design highlight: a free-tier LLM router with fallback

The app uses **no paid LLM APIs**. Every LLM call goes through one router, which tries an ordered chain of providers set in config:

1. **Fine-tuned Qwen** (self-hosted)
2. **Free-tier hosted LLM APIs**
3. **Graceful degradation**: a cached answer, a simpler response without an LLM, or a clear "try again later" message

Planned reliability features: a timeout for each provider, retries with exponential backoff and jitter, handling for 429 and 5xx errors, a circuit breaker per provider, health checks, response caching, idempotent requests, per-user rate limits, and a log of which provider served each request.

## Getting started

Setup instructions will go in `docs/SETUP.md` once the first services exist.

## Progress

- [x] Repository initialised
- [ ] Thin end-to-end slice: upload → process → ask → answer through the router
- [ ] Study plans, quizzes, weak-topic tracking
- [ ] Spaced-repetition worker
- [ ] MCP server + agent loop
- [ ] Fine-tuned model + eval
- [ ] CI/CD + observability

## License

Not chosen yet.
