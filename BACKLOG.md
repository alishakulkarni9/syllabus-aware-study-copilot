# BACKLOG.md

Everything we postponed, so nothing gets lost. Each item says **how** to do it, so I can pick it up on my own.

**Item format:**

```
### <Short title>
- **Why:** what problem it solves / why it was postponed
- **How:** the approach in 2–5 steps
- **Files:** which files/folders it touches
- **Difficulty:** easy | medium | hard
```

---

## To do

### OCR for scanned / handwritten PDFs
- **Why:** v1 only supports PDFs that contain real text. Scanned notes come out empty.
- **How:** detect pages with almost no extractable text, then run OCR on them (e.g. Tesseract) in the worker; store the result like normal text.
- **Files:** `worker/`, `shared/` (text extraction)
- **Difficulty:** medium

### Google sign-in and password reset
- **Why:** v1 only has email + password, with no way to reset a forgotten password.
- **How:** add OAuth login via Google (free); for reset, generate a single-use, time-limited token and email a link (needs a free email service).
- **Files:** `backend/` (auth routes), `frontend/` (login page)
- **Difficulty:** medium

### Cross-encoder reranking
- **Why:** reorders the hybrid search results by true relevance; a further quality boost after RRF.
- **How:** run a small reranker model on the top ~20 results and keep the best 5. First measure that it fits in Render free's RAM and stays within latency targets.
- **Files:** `shared/` (retrieval)
- **Difficulty:** medium

### Semantic cache
- **Why:** the v1 cache only matches identical requests; similar questions still call the LLM.
- **How:** embed each question, look up past questions above a similarity threshold, return the cached answer. Tune the threshold carefully to avoid wrong answers.
- **Files:** `shared/` (router, cache)
- **Difficulty:** medium

### Static type checking
- **Why:** catches wrong types (e.g. passing `None` where a `str` is expected) before running anything. Postponed to keep the first setup small.
- **How:** add `mypy` (or `pyright`) to the dev dependency group, configure it in the root `pyproject.toml`, fix the reported issues, then add it as a CI step after ruff.
- **Files:** `pyproject.toml`, `.github/workflows/`
- **Difficulty:** easy

### Separate test database
- **Why:** integration tests currently write to the local dev database, so test courses and users accumulate there.
- **How:** create a `studycopilot_test` database in compose (an init script, or `POSTGRES_MULTIPLE_DATABASES`), point tests at it with a `TEST_DATABASE_URL`, run `alembic upgrade head` in a session-scoped fixture, and wrap each test in a transaction that's rolled back.
- **Files:** `infra/compose.yaml`, `backend/tests/conftest.py`, `.env.example`
- **Difficulty:** medium

### Handle concurrent duplicate uploads
- **Why:** two simultaneous uploads of the same file can both pass the duplicate check; the second then hits the unique constraint and returns a 500.
- **How:** catch `IntegrityError` on commit in `upload_documents`, roll back, then look up and return the existing document with `duplicate: true`.
- **Files:** `backend/src/api/courses.py`, `backend/tests/test_courses.py`
- **Difficulty:** easy

### Job lease heartbeat
- **Why:** a job running longer than its 5-minute lease can be claimed again by another worker while still running.
- **How:** while a handler runs, a background thread extends `locked_until` every ~60 s (`UPDATE jobs SET locked_until = now() + interval '5 minutes' WHERE id = … AND status = 'running'`); stop it when the job finishes.
- **Files:** `shared/src/shared/jobs.py`, `worker/src/worker/loop.py`
- **Difficulty:** medium

### Postgres row-level security
- **Why:** defence in depth. Even buggy app code couldn't read another user's rows.
- **How:** enable RLS on user-owned tables and set the current `user_id` per DB session; keep the app-level filters too.
- **Files:** DB migrations, `shared/` (DB session setup)
- **Difficulty:** hard

### Generate frontend types from the API
- **Why:** `frontend/src/lib/api.ts` copies the backend's Pydantic models by hand, so the two can drift apart without any error.
- **How:** run `openapi-typescript` against `http://127.0.0.1:8000/openapi.json` to generate a `types.ts`; import from it in `api.ts`; add an npm script and a CI check that the file is up to date.
- **Files:** `frontend/src/lib/`, `frontend/package.json`, CI
- **Difficulty:** easy

### Live document status via Server-Sent Events
- **Why:** the Materials panel asks the server every 2 s while a file is processing. Fine for one student; wasteful at scale.
- **How:** add `GET /courses/{id}/documents/events` that streams status changes (FastAPI `StreamingResponse` with `text/event-stream`; the worker publishes changes with Postgres `LISTEN/NOTIFY` or Redis pub/sub); use `EventSource` in the frontend.
- **Files:** `backend/src/api/courses.py`, `worker/`, `frontend/src/components/Materials.tsx`
- **Difficulty:** medium

### Saved chats
- **Why:** the chat disappears on refresh.
- **How:** add `chats` and `messages` tables (DESIGN.md), save each question and answer in `/ask`, add `GET /courses/{id}/chats`, and load the history in `AskPanel`.
- **Files:** migration, `shared/models.py`, `backend/src/api/ask.py`, `frontend/src/components/AskPanel.tsx`
- **Difficulty:** medium

### Streaming answers
- **Why:** the student waits for the whole answer (a few seconds) with only a "Searching…" line.
- **How:** call Groq with `stream: true`, return a `StreamingResponse` (SSE) from `/ask`, render tokens as they arrive; send the sources first in their own event.
- **Files:** `shared/llm.py`, `backend/src/api/ask.py`, `frontend/src/components/AskPanel.tsx`
- **Difficulty:** medium

### Upload size through Vercel
- **Why:** in production, uploads go browser → Vercel rewrite → Render. Vercel may limit request body size below our 25 MB.
- **How:** check Vercel's current limits at deploy time. If they're too low, upload straight to the backend (enable CORS for the Vercel domain only) or use a presigned upload URL.
- **Files:** `frontend/next.config.ts`, `backend/src/api/main.py`
- **Difficulty:** medium

### Syllabus feature (removed for now)
- **Why:** v1 is notes-only to finish faster. The full syllabus pipeline (extract units/topics with an LLM, review editor, topic coverage) is saved in git at commit `0b99cd4`.
- **How:** `git show 0b99cd4 --stat` lists its files; bring them back with `git checkout 0b99cd4 -- <path>`, renumber its migration after `0003_qa`, and re-add the router in `main.py`.
- **Files:** `shared/src/shared/syllabus.py`, `backend/src/api/syllabus.py`, `frontend/src/components/SyllabusPanel.tsx`, a new migration
- **Difficulty:** medium

### Don't queue two `qa_step` jobs for the same set
- **Why:** pressing Resume twice quickly (or a retry racing a resume) can queue two `qa_step` jobs. Both are safe (each only fills answers that are still empty), but they can answer the same batch twice and waste free quota.
- **How:** lock the set row in `resume` (`with_for_update`) and only enqueue if the status was `failed`; or add a `dedup_key` column to `jobs` with a partial unique index on queued jobs.
- **Files:** `backend/src/api/qa.py`, `shared/src/shared/jobs.py`, a migration
- **Difficulty:** easy

### Server-made PDF for Q&A sets
- **Why:** "Download PDF" uses the browser's print dialog. It works everywhere, but students have to pick "Save as PDF" themselves and the result differs slightly between browsers.
- **How:** render the same HTML on the backend with WeasyPrint (pure Python, but needs GTK on Windows) or in the browser with a library; serve it from `GET /courses/{id}/qa/{sid}/pdf`.
- **Files:** `backend/src/api/qa.py`, `frontend/src/components/QaView.tsx`
- **Difficulty:** medium

### Count Q&A quota by questions, not sets
- **Why:** the daily limit counts sets (2 a day). A 40-question set costs ~14 LLM calls, a 3-question set 1, but both count the same.
- **How:** add the number of questions to the Redis counter (`INCRBY`) and limit e.g. 60 questions a day.
- **Files:** `backend/src/api/rate_limit.py`, `backend/src/api/qa.py`
- **Difficulty:** easy

### Edit or delete a Q&A set
- **Why:** students can't remove a set or fix a bad answer yet.
- **How:** `DELETE /courses/{id}/qa/{sid}` (cascade removes items); a "Regenerate this answer" button that clears one item's answer and queues `qa_step`.
- **Files:** `backend/src/api/qa.py`, `frontend/src/components/QaPanel.tsx`, `frontend/src/components/QaView.tsx`
- **Difficulty:** easy

### Dark mode
- **Why:** many students study at night.
- **How:** add dark values for the `brand-*` and background colours in `globals.css` under `@media (prefers-color-scheme: dark)`, then add `dark:` classes where needed.
- **Files:** `frontend/src/app/globals.css`, components
- **Difficulty:** easy

## Done

- Per-user daily limit on questions (Redis fixed window, fails open if Redis is down): `backend/src/api/rate_limit.py`
- Citation clean-up: 【n】 becomes [n], and citations that point at no source are removed: `shared/src/shared/answering.py`
