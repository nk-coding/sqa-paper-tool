# Overview

The repository holds one tool in three parts:

| Path | Part |
|---|---|
| `backend/` | Python package `sqa_papers`: FastAPI API, MCP server, ingest worker, LangGraph agent |
| `frontend/` | Vue 3 single-page app |
| `infra/` | Dockerfiles, docker-compose, Helm chart |

The project conventions (language, tests, design rules, invariants) are in `CLAUDE.md` at
the repository root. The plan and the decisions behind it are in `docs/PLAN.md`.

Milestones: M0 skeleton and auth · M1 papers and ingest · M2 agent API and MCP ·
M3 collections and BibTeX · M4 chat and reports · M5 search tuning and deployment. Since the
reorganisation of 2026-12-11 (`docs/REORG.md`) the project owns papers, chats, reports and
tokens; collections, the global library and the Wanted inbox are gone.

For a filled instance to click through (users, papers, manuscript, claims, review, sharing),
run `scripts/seed-demo.py` against it: [Demo data](./demo).
