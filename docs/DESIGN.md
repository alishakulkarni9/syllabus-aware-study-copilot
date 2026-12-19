# DESIGN.md

> **I (the owner) write this document.** Claude may critique it and ask questions, but doesn't change it without my explicit OK.
> Fill in each section in my own words. "Not decided yet" plus the options I'm weighing is a valid answer.

---

## 1. Problem and goals

## 2. Non-goals (what this version will NOT do)
1. Do not provide information that user did not ask for. 

## 3. Users and scale estimates
<!-- Back-of-envelope: users, uploads/day, notes size per student, queries/day, storage, LLM calls/day vs free-tier quotas -->
1. Allow around 400-500 GB of material in totality. Upto 5 pdfs at a time.
2. I am still a bit confused with the users as my understanding with multi-user design is not feasible enough. 
3. About LLM calls/day vs free-tier quotas: i'd like to learn more about this from your suggestions because this is a project im buiding in my holidays to improve my understanding, but then i'd like to make a polished project as well. so how should i decide the llm calls and free tier quotas.
 
## 4. Functional requirements
(include login/sign in i think for the user to see their previous chats) a basic username and password.(or actually consider doing whatever is the best for this project)
1. user can upload their documents as context for the chat.
2. the documents they upload remain in the chat and also the list is visible somewhere on the screen. The uploads get cached for that chat for efficient querying and low latency.
3. the user may ask to prepare a set of most probable/important qna's based on the pdfs uploaded.
4. the user may ask doubts and get them cleared instead of having to search for the concept in the pdf manually which can save them time.
5. the user must be able to start a new chat, delete an existing chat from the panel on left, rename a chat if they dont like the name auto-given to it based on the uploads/context, can access any chat on the panel anytime. 
6. make the font clear, not too animated but clean, add a toggle for dark and light theme.
7. we can also have a landing page which would tell the user what this system can do for them; (a) allow study material upload(pdf uploads) (b) converse with the user, answer queries (c) build tests, practice pdf of questions(if it sits in the scope; if not then, just give a set of qnas in the chat). (d) create mcq quizes to test concepts 
(e) basically this:
    Students upload a syllabus, notes (PDFs) and past papers. The system:
    Builds a study plan for each unit
    Generates practice questions from their notes
    Tracks quiz attempts and finds weak topics
    Schedules spaced-repetition revisions as background jobs
    Has an agent that answers questions like "what should I revise today?" by calling tools

## 5. Non-functional requirements
<!-- Latency targets, availability, cost (₹0?), privacy -->


## 6. Core user flows
### 6.1 Upload and process notes
### 6.2 Ask a question (RAG)
### 6.3 Generate and take a quiz
### 6.4 Weak topics and spaced-repetition revisions
### 6.5 Agent: "What should I revise today?"

## 7. Sync vs async
<!-- Which work happens inside the request, which goes to the worker, and why -->

## 8. Components and responsibilities

## 9. Data model
<!-- Main tables, key columns, indexes (including the vector index) -->

## 10. Multi-tenancy and data isolation

## 11. LLM router and fallback strategy
<!-- Provider chain, timeouts, retries, circuit breaker, caching, rate limits, what happens when ALL providers are down -->

## 12. Failure modes and how the system behaves
<!-- Worker dies mid-job, Postgres down, Redis down, LLM 429/timeout, bad PDF, ... -->

## 13. Security and privacy

## 14. Observability
<!-- Logs, request IDs, metrics, traces, what I'd alert on -->

## 15. Deployment
<!-- Where each component runs, free-tier limits, environments -->

## 16. Fine-tuning plan
<!-- Which task, dataset, eval metric, how base vs fine-tuned is compared -->

## 17. Open questions
