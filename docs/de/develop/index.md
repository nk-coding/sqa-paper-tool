# Überblick

Das Repository enthält ein Werkzeug in drei Teilen:

| Pfad | Teil |
|---|---|
| `backend/` | Python-Paket `sqa_papers`: FastAPI-API, MCP-Server, Ingest-Worker, LangGraph-Agent |
| `frontend/` | Vue-3-Single-Page-App |
| `infra/` | Dockerfiles, docker-compose, Helm-Chart |

Die Projektkonventionen (Sprache, Tests, Designregeln, Invarianten) stehen in `CLAUDE.md`
im Wurzelverzeichnis. Der Plan und die Entscheidungen dahinter stehen in `docs/PLAN.md`.

Meilensteine: M0 Gerüst und Anmeldung · M1 Paper und Ingest · M2 Agent-API und MCP ·
M3 Sammlungen und BibTeX · M4 Chat und Berichte · M5 Suchtuning und Bereitstellung. Seit der
Umstellung vom 11.12.2026 (`docs/REORG.md`) besitzt das Projekt Paper, Chats, Berichte und
Tokens; Sammlungen, die globale Bibliothek und der Eingang „Gesuchte PDFs“ sind entfallen.
