# 0001: Repo structure and code sharing

- **Date:** 2026-12-19
- **Status:** Accepted

## Context
The backend API, the worker and the MCP server all need the same logic: DB models, the LLM router and retrieval. Copying that code into each service means bugs get fixed in one place but not the others.

## Options considered
- **A. A shared Python package** (`shared/`) that the backend and worker both import. Clean separation, with slightly more packaging work.
- **B. The worker and MCP server import from `backend/` directly.** Simplest, but they become tied to the backend's internals, and each Docker image includes the whole backend.
- **C. The MCP server calls the backend over HTTP.** The MCP server becomes a thin client and never touches the DB directly.

## Decision
**A combined with C:**
- `shared/` holds the logic used by both the backend and the worker.
- `mcp_server/` does **not** import `shared/`. It calls the backend's HTTP API.

## Consequences
- ✅ Auth, rate limits, per-user data isolation and logging happen in one place, the backend, and MCP tool calls go through them too.
- ✅ The MCP server can be deployed and scaled separately, and stays small.
- ⚠️ Every MCP tool call adds a network hop (more latency, and one more thing that can fail). The MCP server needs its own timeouts and error handling.
- ⚠️ The MCP server needs a way to authenticate to the backend (to be decided in DESIGN.md).
- ⚠️ `shared/` has to be installable by both the backend and the worker, including inside their Docker images.
