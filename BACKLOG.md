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

### Hybrid search (keyword + vector)
- **Why:** vector search misses exact terms like formula names or acronyms. Builds on my unified hybrid RAG project.
- **How:** add a Postgres full-text `tsvector` column to chunks, run keyword and vector search, merge the results with Reciprocal Rank Fusion.
- **Files:** `shared/` (retrieval), a DB migration
- **Difficulty:** medium

### Semantic cache
- **Why:** the v1 cache only matches identical requests; similar questions still call the LLM.
- **How:** embed each question, look up past questions above a similarity threshold, return the cached answer. Tune the threshold carefully to avoid wrong answers.
- **Files:** `shared/` (router, cache)
- **Difficulty:** medium

### Practice paper as a real PDF
- **Why:** v1 offers generated Q&A as a Markdown download only.
- **How:** render the Q&A to HTML, then convert it to PDF with a free library on the server.
- **Files:** `backend/`, `frontend/`
- **Difficulty:** easy

### Postgres row-level security
- **Why:** defence in depth. Even buggy app code couldn't read another user's rows.
- **How:** enable RLS on user-owned tables and set the current `user_id` per DB session; keep the app-level filters too.
- **Files:** DB migrations, `shared/` (DB session setup)
- **Difficulty:** hard

## Done

_(empty)_
