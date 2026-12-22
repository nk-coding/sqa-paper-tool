# Overview

The repository holds one tool in three parts:

| Path | Part |
|---|---|
| `backend/` | Python package `sqa_papers`: FastAPI API, MCP server, ingest worker, LangGraph agent |
| `frontend/` | Vue 3 single-page app |
| `infra/` | Dockerfiles, docker-compose, Helm chart |

The project conventions (language, tests, design rules, invariants) are in `CLAUDE.md` at
the repository root; the decisions and their reasons are the ADRs (`decisions/`). The **project** owns
everything: its papers, the optional manuscript, chats, reports, claims, comments and tokens. Outside
projects there are only the project list, settings and admin.

For a filled instance to click through (users, papers, manuscript, claims, review, sharing),
run `scripts/seed-demo.py` against it: [Demo data](./demo).
