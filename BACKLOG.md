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

### Postgres row-level security
- **Why:** defence in depth. Even buggy app code couldn't read another user's rows.
- **How:** enable RLS on user-owned tables and set the current `user_id` per DB session; keep the app-level filters too.
- **Files:** DB migrations, `shared/` (DB session setup)
- **Difficulty:** hard

## Done

_(empty)_
