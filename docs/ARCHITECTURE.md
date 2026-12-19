# ARCHITECTURE.md

How the components connect, as built. This describes the system as it actually is, so update it whenever a component is added or changed.
The design reasoning lives in `DESIGN.md`. The individual decisions live in `decisions/`.

---

## 1. System diagram
_(Mermaid diagram, to be added once DESIGN.md is drafted)_

## 2. Components

| Component | Folder | Runs on | Responsibility | Talks to |
|---|---|---|---|---|
| Frontend | `frontend/` | | | |
| Backend API | `backend/` | | | |
| Worker | `worker/` | | | |
| Shared package | `shared/` | (library) | | |
| MCP server | `mcp_server/` | | | |
| Model / ML | `ml/` | | | |

## 3. Request flows
_(Step by step for each core flow, written as each one gets built)_

## 4. Data stores
_(Postgres tables, pgvector index, Redis keys and queues)_

## 5. LLM router and fallback chain
_(Provider order, timeouts, breaker settings, as configured)_

## 6. Observability
_(Log format, request ID propagation, metrics exposed)_
