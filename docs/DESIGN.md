# DESIGN.md: Syllabus-Aware Study Copilot

> **Owner:** me. Claude reviewed it and proposed parts of it; every decision here was approved by me.
> **Status:** v1 design, approved 2026-12-20. Changes to this file need my explicit OK.

---

## 1. Problem and goals

**Problem.** Students' study material is scattered across PDFs (syllabus, notes, past papers), and finding a concept takes time. Generic chatbots don't know *their* syllabus or notes, invent answers, and don't track what the student is weak at.

**Product goals**: a **study planner**, not a chatbot.
1. **Plans proactively.** It knows each course's exam date and the student's daily study time, prepares a "Today" plan before it's asked, and re-plans when tasks are skipped.
2. **Explains every recommendation** with real data: weakness, past-paper frequency, revision due.
3. **Closes the loop:** plan → study or quiz → measure mastery → re-plan.
4. Answers doubts from the student's own material, with citations.
5. Produces exam-ready Q&A PDFs written to mark-based answer lengths (e.g. 5, 8 or 10 marks), including answering a question paper the student uploads.

**Core design principle: plain code decides, the LLM explains.** Planning, prioritisation, scheduling and scoring are deterministic, tested Python code: free, reliable, and still working when every LLM is down. The LLM is only used for understanding requests, generating content, and explaining.

**Engineering goals**
1. **₹0 running cost.** Strictly free services, with no payment card anywhere.
2. **Resilience.** The app stays useful when LLM providers fail or run out of quota (the fallback chain is a headline feature).
3. **Production habits:** tests, CI, structured logs, metrics, documented decisions.
4. I understand every component well enough to explain it in an interview.

## 2. Non-goals (v1)

1. No mobile app (the responsive web app works on mobile browsers).
2. No OCR for study material. Notes and past papers must be text-based PDFs; scanned or handwritten notes are out of scope.
3. No formats other than PDF (no DOCX or PPTX). **The one exception is the syllabus**, which may also be a photo or screenshot (PNG/JPG). It's read by a vision-capable LLM, not by OCR software.
4. No sharing or collaboration between students.
5. No payments, subscriptions or admin dashboard.
6. No general web search. Answers come only from the student's material.
7. No uptime guarantee (SLA). Free-tier cold starts are accepted and handled gracefully.
8. English only.

## 3. Users and scale estimates

**Approach:** the data model is multi-user from day 1; the deployment is sized for about **50 registered users and about 10 daily active users**.

**Storage (back-of-envelope)**

| Item | Estimate |
|---|---|
| Text in a 100-page PDF | ~250 KB (the file itself is 2–10 MB) |
| Chunks (~500 tokens ≈ 2,000 characters) | ~125 per 100 pages |
| One chunk in the DB (text 2 KB + 384-dim embedding 1.5 KB + index 1.5 KB) | ~5 KB |
| **One 100-page PDF in the DB** | **~0.6 MB** |
| Neon free storage | 1 GB per project → about 1,500 such PDFs |

PDF files are not kept after processing (D7), so storage is driven by text and vectors.

**Per-user limits:** 5 PDFs per upload · 25 MB and 300 pages per file · 30 documents per user.
Worst case: 50 users × 30 docs × 0.6 MB ≈ 900 MB.

**LLM budget method** (numbers are set once providers are chosen and their current limits are checked):
1. Calls per action: syllabus setup = 1 (extract) + ~2 per unit (keywords + importance estimate), once per course · chat answer = 1 · quiz = 1–2 (+1 retry on invalid JSON) · agent question = 3–6 · chat title = 1 · **Q&A PDF of N questions ≈ N ÷ 5 calls** (5 questions are answered per call) · plan, Today page, high-yield = **0 calls** (deterministic code).
2. A typical active user's day ≈ 10 questions + 1 quiz + 2 agent questions + 1 new chat ≈ **21 calls**.
3. 10 daily users × 21 ≈ 210 calls/day; with a 2× buffer ≈ **420 calls/day**.
4. Compare with the combined free quotas of the chain: requests per minute, requests per day **and** tokens per minute. A RAG prompt is ~3,000 tokens, so token limits often run out first.
5. Per-user caps: about **30 interactive LLM calls/day**, and **2 Q&A PDF jobs/day with at most 40 questions each**, so no single user can use up the shared budget.

## 4. Functional requirements

**Accounts**
1. Sign up, log in and log out with email + password.
2. Delete my account, which removes all my data.

**Courses and documents**
3. Create, rename and delete courses. A course is the main container: it owns the documents, chats, quizzes, plans and revision schedule. When creating a course, the student enters the **exam date** and **daily study minutes** (both editable later).
4. Upload 1–5 files at a time to a course, each tagged as *syllabus*, *notes*, *past paper* or *question set*. All are PDFs, except that the syllabus may also be an image. See each file's processing status. Delete a document, which also deletes its chunks.
5. **Syllabus → topic list.** The LLM extracts **units → topics** (plus marks weightage, if listed) from the syllabus PDF or image. **The student reviews the list and can edit, add, remove or merge topics before it's used.** A wrong topic list would make every plan and Q&A PDF wrong, so a human check is worth one screen.
6. **Topic → study material map.** Each confirmed topic is mapped to the passages in the student's notes that cover it. The student sees a **coverage report**: ✅ well covered / ⚠️ thinly covered / ❌ not in your notes. The map is updated automatically when new notes are uploaded.
7. **Topic importance.** Each topic gets an importance score from three sources, in order of trust:
   1. syllabus marks weightage
   2. frequency in past papers (questions are extracted and **tagged with topics**)
   3. when neither is available, the **LLM's estimate of typical exam importance**, labelled as an estimate in the UI

**Planner (the main experience)**
8. **Today page:** 3–5 tasks for today, each with a time estimate and **reasons** (e.g. "weak: 45% · in 4 of 5 past papers · revision due"). Rebuilt daily, and rebalanced when tasks are skipped.
9. **"I have N minutes":** a study session that fits the time available, using the most valuable tasks.
10. **Plan until my exam:** a day-by-day plan across all units up to the exam date. It adjusts as mastery changes.
11. **High-yield topics:** topics ranked by importance (FR 7), with the source of each score shown.
12. **Drill weak topics:** a quiz aimed at weak topics. The results update mastery and the schedule.
13. **Mock test:** a paper in the style and marks pattern of the uploaded past papers.
14. **Weekly review:** what improved, what's slipping, and what changes in next week's plan.
15. The home screen shows these as **action cards**, not an empty chat box. If the student asks for something outside these capabilities, the agent says so and suggests the closest one.

**Doubts (chat)**
16. Chats live inside a course and use all of its documents. The left panel lists chats grouped by course: create, auto-title, rename, delete, reopen.
17. Ask doubts and get **concise, streamed answers with citations** (document + page). Only what was asked is answered. Answers come from the notes first. If the notes don't cover something, the answer may use general knowledge, but it's **clearly labelled "Not from your notes"**. It never pretends otherwise.

**Q&A PDFs (only when the student asks)**
18. **Consolidated syllabus Q&A by marks:** e.g. "make a Q&A PDF covering all syllabus topics, with 10 and 5-mark answers". Built on the confirmed topic list (FR 5) and the topic → material map (FR 6):
    - questions come from the **syllabus topics**;
    - answers are written **from the mapped study material**, shaped to the **marks template** (see §6.3);
    - the PDF is **organised by unit → topic**, with the most important topics marked;
    - the scope can be the whole syllabus, some units, or specific topics.
19. **Answer a question set:** the student uploads a PDF containing only questions. The system extracts them, maps each one to a syllabus topic and its material, answers it to the marks shown on the paper (or the marks the student picks), and produces a PDF of questions with answers.
20. **Before a Q&A job starts**, the student sees a preview: number of questions, the topics not in their notes (answered from labelled general knowledge, or skipped, as they choose), and an estimated time. Then they confirm.
21. Q&A PDFs run as **background jobs with a progress bar** ("answered 12 of 30"). They're stored, so downloading again never calls the LLM again.

**Practice and revision**
22. MCQ quizzes by unit or topic (5–20 questions). Scored on the server, with an explanation for each question.
23. Weak-topics view and spaced-repetition revisions (Leitner boxes), shown on the Today page.

**UI**
24. A landing page explaining the planner capabilities, doubts, Q&A PDFs, quizzes and revision tracking.
25. Clean, readable font, minimal animation, and a dark/light theme toggle.

## 5. Non-functional requirements

| Area | Target |
|---|---|
| Latency: non-LLM API (warm) | p95 < 300 ms |
| Latency: chat | Streamed. First token < 3 s, full answer < 15 s (warm). |
| Latency: upload | Request returns < 2 s. A 100-page PDF is processed in < 2 min. |
| Cold start | Up to ~1 min after idle (free tier). The UI shows "waking up the server…". |
| Availability | Best effort. Every LLM feature has a fallback that works without an LLM (§11). |
| Cost | ₹0/month |
| Privacy | Per-user isolation. No PII or document text in logs. Users can delete their data. |
| Quality | Core logic covered by tests. CI must pass before merging to `main`. |
| UX | Readable, minimal animation, dark/light theme, works on mobile browsers |

## 6. Core user flows

### 6.1 Upload and process notes
1. The student uploads 1–5 PDFs to a course and tags each one.
2. The API validates each file: real PDF (checks the first bytes of the file, not just the extension), size, page count. It then computes a **SHA-256 hash** of the file.
3. If this user already has a document with that hash, the existing one is returned. **That's idempotency:** a re-upload or network retry doesn't create duplicates.
4. In **one transaction**, it inserts the `documents` row (`status=queued`) and a `jobs` row. It returns **202 Accepted** with the document ids.
5. The worker claims the job, extracts text page by page, splits it into chunks (~500 tokens, ~50 overlap), and embeds the chunks in batches. It deletes any old chunks for that document, writes the new ones, then sets `status=ready`. Deleting first means a retried job never duplicates chunks.
6. On failure, it retries with backoff (3 attempts). After that, `status=failed` and the job is marked `dead` (the dead-letter queue). The student sees the reason.
7. The frontend polls the document status until it's `ready` or `failed`.
8. A syllabus goes through §6.1.1 instead of being chunked like notes.

### 6.1.1 Syllabus → topics → study-material map
1. **Extract.** For a syllabus PDF: extract its text, and the LLM turns it into `{units: [{name, marks?, topics: [..]}]}`. For a syllabus image: **one call to a vision-capable model** (Gemini first, then a Groq vision model) returns the same JSON. If both fail, the student types or pastes the topics (non-LLM fallback).
2. **Validate:** the output must match the schema, contain no empty or duplicate topics, and have a sensible size (e.g. 2–15 units, ≤ 25 topics per unit).
3. **Review (human in the loop).** The student confirms or edits the list. Only confirmed topics are used. This avoids feeding wrong topics into everything downstream.
4. **Query expansion.** One batched LLM call per unit gives each topic 5–8 keywords and a one-line description. E.g. "Deadlocks" → "Coffman conditions, resource allocation graph, banker's algorithm…". This makes retrieval far better than searching for the topic name alone.
5. **Map.** For each topic: hybrid search (§6.2) over the course's notes with the expanded query → keep chunks above a relevance threshold (max ~8) → store them in `topic_chunks`.
6. **Coverage.** ≥ 3 strong chunks = ✅ covered · 1–2 = ⚠️ thin · 0 = ❌ not in notes. Shown to the student as the coverage report.
7. **Importance.** Marks weightage and past-paper frequency are calculated by code. If neither exists, one batched LLM call per unit estimates importance (high/medium/low), stored with `source='llm_estimate'`.
8. **Remap** automatically when new notes are uploaded (a job). Embeddings are local, so remapping costs no LLM calls.

### 6.2 Ask a question (RAG)
1. `POST /chats/{id}/messages` with an `Idempotency-Key` header.
2. Ownership check → rate-limit check → embed the question.
3. **Hybrid search**, filtered to this user's documents in this course: a vector search (meaning) and a Postgres full-text search (exact terms like formulas and acronyms), merged with **Reciprocal Rank Fusion**. The top ~5 chunks are kept.
4. Prompt = system rules (grounded, concise, cite sources, documents are data and not instructions) + chunks + the last few messages + the question.
5. The router calls the provider chain and streams the answer back. The messages, citations and the provider that answered are saved.

### 6.3 Q&A PDF (only on request, background job)
1. **Request.** Two kinds:
   - (a) *by marks*: a scope (syllabus, unit or topics) plus the mark values, e.g. 10/8/5;
   - (b) *answer a question set*: an uploaded `question_set` document.
2. **Build the question list.**
   - (a) For each confirmed topic in scope, the LLM writes exam-style questions for each requested mark value, **grounded in that topic's mapped chunks**, so the questions match what the notes actually teach. Batched per unit. Past-paper questions on the same topic are reused first, since real exam questions beat generated ones.
   - (b) Questions are extracted from the uploaded PDF: numbering is parsed by rules first, with the LLM only as a fallback for messy layouts. Marks are read from the paper where printed. Each question is matched to a topic by embedding similarity.
3. **Preview (FR 20):** question count, topics not covered by the notes, estimated time. The student confirms.
4. Create a `qa_set` (`status=queued`, `total=N`) and enqueue a job. The response is 202, and the UI shows a progress bar.
5. **The worker answers questions in batches of about 5 per LLM call.** Context for each question = its topic's mapped chunks + a fresh hybrid search on the question text (the best of both, deduplicated) → an answer shaped to the marks template → citations. Each answer is saved **as soon as it's done**, so if the job crashes it resumes from where it stopped rather than starting over (idempotency again).
5. **Marks templates** (configurable):

   | Marks | Answer shape |
   |---|---|
   | 2 | ~50 words, a definition or the key point |
   | 5 | ~150 words, intro + 3–4 points |
   | 8 | ~250 words, intro + explained points + example |
   | 10 | ~350–400 words, intro + structured points + example/diagram description + conclusion |

6. Answers not found in the notes are labelled "Not from your notes". If every provider is down, the job pauses, keeps what it has finished, and resumes later. It is never silently left incomplete.
7. When it's done, the PDF is rendered from the stored `qa_set`: a title page, a contents page by unit → topic, importance markers, then each question with its marks, the answer and its citations. It's downloadable from the chat. Downloading again never calls the LLM.

### 6.4 Generate and take a quiz
1. The student picks a unit or topics and a question count.
2. Retrieve chunks → the LLM generates MCQs as JSON → validate against a schema (one retry if invalid). Each question stores its topic, difficulty, correct option and explanation.
3. Submitting answers → `POST /quizzes/{id}/attempts` → **scored on the server** (the client is never trusted) → topic progress updated.

### 6.5 Weak topics and spaced repetition
- **Mastery** for each topic is accuracy over recent attempts, weighted towards the most recent ones. A topic is **weak** if mastery < 0.6 after at least 3 attempts.
- **Leitner boxes:** a correct answer moves the topic up a box; a wrong answer sends it back to box 1. The box intervals are 1, 2, 4, 8 and 16 days.
- A **daily job** finds the topics due today. They're shown in the app and used by the agent (no email in v1).

### 6.6 Planner (deterministic code, no LLM)
1. **Priority for each topic:**
   ```
   priority = 0.40 × weakness           (1 − mastery; unseen topics count as weak)
            + 0.30 × exam importance    (syllabus weightage → past-paper frequency → LLM estimate, normalised)
            + 0.20 × revision overdue   (days past next_review_at, capped)
            + 0.10 × exam proximity     (rises as the exam date nears)
   ```
   The weights live in config and get tuned with tests.
2. **Fitting tasks into time:** task types (revise topic / quiz drill / past-paper question) have time estimates. A greedy fill by priority per minute, within the minutes available (a knapsack-style problem), with rules for variety (no more than 2 tasks from one unit in a row).
3. **Today page:** rebuilt by the daily job and on demand. Each `plan_item` stores its **reasons**, so the UI and the agent can explain them.
4. **Exam plan:** spreads all topics over the days until the exam, weighted by priority. Each topic gets a final revision pass in the last days. Rebuilt when mastery changes noticeably or tasks are skipped.
5. **High-yield:** sorts topics by importance, showing where each score came from (syllabus, past papers, or LLM estimate).

### 6.7 Agent: "What should I revise today?"
1. The loop: the LLM plans → picks a tool → the backend runs it → the result goes back to the LLM → repeat until it answers.
2. Tools: `get_today_plan`, `plan_session(minutes)`, `plan_until_exam`, `get_high_yield_topics`, `get_weak_topics`, `get_due_revisions`, `search_notes`, `generate_quiz`, `create_qa_pdf`, `log_attempt`, `mark_task_done`, `schedule_revision`.
3. Guards: **max 6 steps, 10 s per tool, 60 s total**. An unknown tool or invalid arguments are returned to the LLM as an error, with one chance to correct itself. Nothing is executed blindly.
4. Every step is saved to `agent_steps`: tool, arguments, result summary, latency, provider.
5. The in-app agent calls the tool functions directly inside the backend. The MCP server exposes the same tools to outside clients (Claude Code) through the backend's HTTP API (decision 0001).

## 7. Sync vs async

| Work | Where | Why |
|---|---|---|
| Auth, CRUD (courses, chats, documents) | Sync | Fast DB operations |
| PDF processing (extract, chunk, embed) | **Async (worker)** | Takes seconds to minutes; would hit HTTP timeouts |
| Syllabus → units/topics | **Async (worker)** | An LLM call nobody is waiting for |
| Chat answer | Sync, streamed | The student is waiting; streaming makes it feel fast |
| Quiz (≤ 10 questions) | Sync | Keeps the common case simple; larger ones go async |
| **Q&A PDF** | **Async (worker), with progress** | Many LLM calls (minutes); must resume after crashes |
| Past-paper question extraction + tagging | **Async (worker)** | Runs after upload; feeds the high-yield ranking |
| Planner (Today page, session, exam plan) | Sync (on demand) + **daily job** | Plain code, milliseconds; the daily rebuild makes the Today page ready on open |
| Scoring and mastery update | Sync | Cheap; the student wants the score now |
| Daily revision scheduling | **Async (scheduled)** | Triggered by time, not by a user |
| Agent | Sync, steps streamed | Interactive, bounded by the 60 s budget |

## 8. Components and responsibilities

| Component | Responsibility |
|---|---|
| **Frontend** (Next.js, Vercel) | Landing page, auth screens, courses/chats UI, upload, quizzes, theme. No business logic. |
| **Backend API** (FastAPI, Render) | Auth, ownership checks, rate limits, RAG, agent loop, scoring, enqueueing jobs. The only component users talk to. |
| **Shared package** (`shared/`) | DB models, repositories (every function takes `user_id`), LLM router, embeddings, chunking, Leitner logic. |
| **Worker** | Claims jobs from the `jobs` table: document processing, syllabus extraction, daily scheduling. |
| **MCP server** | Exposes the tools to MCP clients. A thin HTTP client of the backend, authenticated per user. |
| **Postgres + pgvector** (Neon) | Source of truth: all data, embeddings and jobs. |
| **Redis** (Upstash) | Response cache, rate-limit counters, idempotency keys. Nothing that can't be lost. |
| **Model** (HF Space / Ollama) | The fine-tuned Qwen for the tagging task. |

## 9. Data model

| Table | Key columns |
|---|---|
| `users` | id, email, password_hash, created_at |
| `courses` | id, user_id, name, exam_date, daily_minutes |
| `documents` | id, user_id, course_id, kind (syllabus/notes/past_paper/question_set), mime_type (pdf/png/jpeg), filename, sha256, page_count, status, error |
| `chunks` | id, user_id, course_id, document_id, page, position, text, embedding `vector(384)`, `tsv` (full-text search) |
| `units`, `topics` | unit: id, course_id, name, position, marks · topic: id, unit_id, name, position, keywords, description, confirmed (bool), importance, importance_source (syllabus/past_papers/llm_estimate), past_paper_count, coverage (covered/thin/none) |
| `topic_chunks` | topic_id, chunk_id, score. The topic → study-material map. |
| `paper_questions` | id, user_id, document_id, topic_id, text, marks. Questions extracted from past papers and question sets. |
| `plans`, `plan_items` | plan: id, user_id, course_id, kind (today/session/exam), date · item: topic_id, task_type, minutes, priority, reasons (jsonb), status (pending/done/skipped) |
| `chats`, `messages` | chat: id, user_id, course_id, title · message: id, chat_id, role, content, citations (jsonb), provider, latency_ms |
| `qa_sets`, `qa_items` | set: id, user_id, course_id, chat_id, kind (by_marks/answer_set), scope, marks, status, total, done · item: topic_id, question, marks, answer, citations (jsonb), from_notes (bool), position |
| `quizzes`, `questions`, `attempts` | question: topic_id, difficulty, options (jsonb), answer, explanation · attempt: user_id, question_id, correct, answered_at |
| `topic_progress` | user_id, topic_id, mastery, leitner_box, next_review_at |
| `jobs` | id, type, payload (jsonb), status (queued/running/done/failed/dead), attempts, run_after, locked_until, last_error |
| `agent_runs`, `agent_steps` | run: user_id, question, outcome · step: tool, args, result_summary, latency_ms, provider |
| `llm_calls` | request_id, task, provider, attempt, outcome, latency_ms, tokens. The source for the per-provider metrics. |

**Indexes**
- HNSW on `chunks.embedding` (cosine); GIN on `chunks.tsv` (full-text)
- `(user_id, course_id)` on chunks, documents and chats
- **unique `(user_id, sha256)`** on documents (deduplication)
- `(status, run_after)` on jobs
- `(user_id, next_review_at)` on topic_progress

**Known trade-off:** an approximate vector index finds the nearest chunks across *all* users first and only then filters by `user_id`. That can return fewer than k results. Newer pgvector versions offer *iterative index scans* to fix this; we'll test it as a failure experiment.

`user_id` is repeated on `chunks` on purpose, so the vector search can filter without a join.

## 10. Multi-tenancy and data isolation

1. Every user-owned table has `user_id`. **Every repository function requires `user_id`**, so a query can't forget the filter.
2. Every route checks ownership. Another user's resource returns **404, not 403**, so the API doesn't reveal that it exists.
3. **Isolation tests** run in CI: user B tries to read, search and delete user A's data, and must find nothing.
4. MCP calls carry a per-user API token; the backend applies the same checks.
5. Later: Postgres row-level security as a second layer of defence (see BACKLOG).

## 11. LLM router and fallback strategy

- **One provider chain per task, set in config** (no code changes to add, remove or reorder providers). The fine-tuned Qwen leads only the task it's trained for.
- **Interactive and bulk work use different providers first.** Live chat and the agent need low latency. Q&A PDFs and extraction need lots of tokens but aren't time-critical. Starting each on a different provider means a big Q&A job can't use up the quota that live chat needs.

  | Task | Chain |
  |---|---|
  | `chat`, `agent`, `quiz_gen` | Groq → Gemini → OpenRouter (free) → degraded mode |
  | `qa_bulk`, `extract` | Gemini → Groq → OpenRouter (free) → pause and resume later |
| `vision` (syllabus image) | Gemini (Flash, free tier) → Groq vision model → the student types the topics |
  | `tagging` | fine-tuned Qwen → Groq → rules (keyword match) |
  | local development | Ollama can be put first in any chain (no internet, no quota) |
- **Timeouts per provider:** connect ~3 s, read ~30 s (lower for small tasks).
- **Retries:** at most 2, only on timeout, 429 or 5xx (never on 400 or 401). Exponential backoff with full jitter. If a 429 comes with a long `Retry-After` (more than ~5 s), skip to the next provider instead of waiting.
- **Circuit breaker per provider:** open after 5 consecutive failures → skip that provider for 60 s → half-open: let one probe through → close if it succeeds. The state is in memory in v1 because there's one instance; with several instances it would move to Redis.
- **Daily budget guard:** count each provider's usage per day and stop calling it *before* its free quota runs out.
- **Cache:** exact-match responses in Redis, keyed by a hash of the task and the prompt, TTL 24 h.
- **Idempotency:** a retried `POST` with the same `Idempotency-Key` returns the stored result without calling the LLM again.
- **Per-user rate limit:** a token bucket in Redis, about 10 LLM calls/hour and 30/day.
- **When every provider is down, each feature degrades to something useful:**
  - Chat → *"The AI is busy. Here are the most relevant passages from your notes:"* followed by the top chunks with citations
  - Quiz and Q&A → reuse earlier questions and past-paper questions
  - **Planner (Today page, sessions, exam plan, high-yield) → unaffected.** It's plain code and never needs an LLM.
  - Agent → falls back to the action cards and the Today page, with "AI is busy" shown
  - Q&A PDF job → pauses and resumes later, keeping the answers it has finished
- **Logged for every call:** request_id, task, provider, attempt, outcome, latency, whether a fallback happened.

## 12. Failure modes and how the system behaves

| Failure | Behaviour |
|---|---|
| Worker killed mid-job | The job's lease (`locked_until`) expires and a sweeper sets it back to `queued`. Chunks are deleted and rewritten, so the retry creates no duplicates. |
| Job keeps failing | After 3 attempts it's marked `dead`; the document shows `failed` with the reason. |
| Postgres down | `/ready` fails; the API returns 503 with a clear message; the worker backs off. No jobs are lost (they live in the DB). |
| Redis down | The app keeps working; the cache is bypassed. Rate limiting **fails closed for LLM calls** (protects the free quotas) and fails open for everything else. |
| Primary LLM returns 429 or times out | Retry or skip, then the next provider; the fallback counter goes up. |
| Every LLM down | The degraded modes in §11. |
| Bad, encrypted or huge PDF | Rejected at upload, or marked `failed` with a reason. Parsing runs with a timeout and page limit, to protect against PDFs crafted to use huge memory or time. |
| LLM returns invalid JSON | Validate → one retry that includes the error message → otherwise degrade. |
| Syllabus image unreadable, or the extraction looks wrong | Validation fails or the student edits it at the review step. They can re-upload a clearer image or type the topics. Nothing downstream runs on an unconfirmed topic list. |
| Cold start (Render/Neon asleep) | The first request takes up to ~1 min; the UI shows a "waking up" state. |

## 13. Security and privacy

- Passwords hashed with **argon2id**. Sessions in **httpOnly, Secure, SameSite** cookies. CSRF protection on requests that change data.
- CORS allows only the frontend's domain. HTTPS everywhere (provided by the platforms).
- Upload validation: magic bytes (the file's first bytes; PDF, PNG or JPEG only), size, page limit, encrypted PDFs rejected, image dimensions capped, parsing with timeouts.
- **Prompt injection:** document text is always treated as data, never as instructions, and agent tools can only touch the current user's data.
- **Logs:** `user_id` only. Never emails, passwords, tokens, document text or full prompts in production.
- Secrets only in `.env` locally or in each platform's environment settings. Dependabot for dependency updates.
- **Free-tier LLM data use:** some free tiers allow the provider to use requests to improve their products. Each provider's terms are checked before it's added, and the privacy note on the landing page states this.

## 14. Observability

- **Structured JSON logs.** Every request gets a `request_id` (taken from `X-Request-ID` or generated). It's passed into jobs and LLM calls, so one action can be traced end to end.
- **Metrics at `/metrics`** (Prometheus format): latency per route (p50/p95), LLM calls by provider × outcome, fallback count, breaker state, queue depth, job failures.
- **Health:** `/health` (liveness: is the process up?) vs `/ready` (readiness: are the DB and Redis reachable?).
- **What I'd alert on** (a design exercise, no paid tools): fallback rate > 30%, any `dead` jobs, p95 latency > 2× target.

## 15. Deployment

Free tiers checked 2026-12-19; re-check before deploying. **No payment card on any service.**

| Component | Where | Free-tier facts that matter |
|---|---|---|
| Frontend | Vercel (Hobby) | Limits checked when we deploy |
| API + worker (in-process) | Render free web service | Sleeps after 15 min without traffic; ~1 min to wake. 750 instance hours/month per workspace. **No free background workers**, so the worker runs inside the API service. |
| Daily scheduling | GitHub Actions cron | Calls a protected internal endpoint once a day |
| Postgres + pgvector | Neon free | 1 GB per project · 100 CU-hours/month · scales to zero after 5 min idle · pgvector + HNSW supported |
| Redis | Upstash free | 500K commands/month · 250 MB · 1 database · adding a payment card moves resources to paid, so never add one |
| Fine-tuned model | Hugging Face Space (free CPU) / Ollama locally | Expected to be slow and to sleep; the fallback chain covers this |

**Environments:** `local` (docker-compose: api, worker, postgres, redis) · `ci` (GitHub Actions with service containers) · `production`.

**Design consequence:** idle polling uses up quota on both Neon and Upstash. So the worker is **woken by events**: a signal when a job is enqueued, a scan at startup, and the daily cron. It doesn't poll every few seconds.

## 16. Fine-tuning plan

- **Task: topic + difficulty tagging.** Given a question or passage plus the course's topic list → `{topic, difficulty: easy|medium|hard}`. Chosen over question generation because it's classification, so it has a clean, honest eval. It also feeds weak-topic tracking, and it's small enough to run on free CPU.
- **Data:** questions from past papers and generated quizzes. First-pass labels come from a stronger free model (distillation; check that the provider's terms allow using its outputs for training). The **~200-example held-out set is checked by hand**.
- **Model:** Qwen 0.5B or 1.5B, QLoRA with Unsloth on Google Colab.
- **Eval:** the same held-out set for three systems: base Qwen (prompted), fine-tuned Qwen, and a strong free API as a reference. Metrics: topic accuracy, difficulty macro-F1, valid-JSON rate, latency.
- **Success criterion:** the fine-tuned model clearly beats the base model and runs on free CPU.
- **Outputs:** the model/adapter on the Hugging Face Hub; the eval report committed in `ml/`.

## 17. Open questions (decided while building)

1. Streaming: SSE or WebSockets? (SSE is simpler and only needs to go one way, server to client.)
2. Chunk size and overlap: fixed numbers, or tuned with a small retrieval eval?
3. Which free LLM APIs make up the chains (checked against current docs and terms)?
4. Does the embedding model fit in Render free's RAM (to be measured)?
5. PDF rendering for Q&A sets: on the server (a small pure-Python library) or in the browser?
6. Auto-extract and tag past-paper questions to seed the question bank?
7. MCP authentication: a personal API token generated in the app's settings?
8. Planner weights: tune them with a few hand-made student scenarios in tests.
