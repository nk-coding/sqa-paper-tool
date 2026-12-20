# Parallel-build contracts (M0–M2 bootstrap, 2026-12-10)

> **Superseded in part 2026-12-11 → [REORG.md](REORG.md)** (wins where they disagree): the project
> owns papers, chats, reports and tokens. The collections, paper requests, global paper/chat/report
> routes, user-wide tokens and the Library/Collections/Wanted views described below were removed
> (tables dropped by `migrations/010_drop_pre_project_tables.sql`). Kept as history.

Shared agreements so several agents can build in parallel without touching each
other's files. Read with docs/PLAN.md. If you need something owned by another stream,
code against the contract below and note the gap in your report — do not edit their files.

## Layout and ownership

| Path | Owner stream |
|---|---|
| `backend/pyproject.toml`, `backend/src/sqa_papers/{__init__,config,cli,db,jobs,worker}.py`, `backend/src/sqa_papers/auth/**`, `backend/src/sqa_papers/api/{__init__,app,deps,errors}.py`, `api/routes/{health,auth,users,tokens}.py`, `migrations/001_core.sql` | **A core** |
| `backend/src/sqa_papers/ingest/**`, `migrations/003_items.sql`, `backend/scripts/fetch_samples.py` | **B ingest** |
| `backend/src/sqa_papers/{blobs,papers,collections,bibtex,metadata,identifiers}.py` (or packages), `api/routes/{papers,collections,requests}.py`, `migrations/002_papers.sql` | **C library** |
| `backend/src/sqa_papers/{llm,llm_mock}.py`, `backend/src/sqa_papers/access/**` (item access, budget, audit, verify), `backend/src/sqa_papers/mcp_server.py`, `api/routes/{agent_v1,items}.py`, `docs/agents/**` | **D agent API** |
| `frontend/**` | **E frontend** |
| `infra/**`, `.github/workflows/**`, `.env.example`, `scripts/**` | **F infra** |

Tests: `backend/tests/test_<stream>_*.py` per stream, `frontend/src/**/*.test.ts`. Test file
names unique repo-wide. Nobody commits — the coordinator commits.

## Backend basics (A provides, everyone uses)

- Python ≥3.12 (images 3.14), uv, package `sqa_papers` in `backend/src/sqa_papers`,
  console script `sqa-papers` with `serve | worker | migrate | create-admin`.
- `pyproject.toml` deps (A adds all up front): fastapi, uvicorn[standard], python-multipart,
  psycopg[binary,pool]>=3.2, pgvector, argon2-cffi, httpx, pyjwt, pyyaml, lxml,
  python-ulid, pypdfium2>=5.15.2, bibtexparser==2.0.0b9, langgraph, langchain-core,
  langchain-openai, fastmcp>=2.12 (latest), `[project.optional-dependencies] ingest = ["docling"]`.
  Dev: pytest, ruff (line length 110). Need another dep? Say so in your report.
- `sqa_papers.config.settings` (frozen dataclass from env, own tiny `.env` loader):
  `DATABASE_URL` (default `postgresql://papers:papers@localhost:5432/papers`), `DATA_DIR`
  (`./data`), `HOST`/`PORT` (`127.0.0.1`/`8050`), `PUBLIC_BASE_URL`
  (`http://localhost:5173`), `SESSION_COOKIE` (`sqa_session`), `SESSION_DAYS` (14),
  `SECRET_PEPPER`, `GROBID_URL` (`http://localhost:8070`), `LLM_PROVIDER` (`mock|openai`,
  default mock), `LLM_BASE_URL` (`https://llm-proxy.sqa.iste.uni-stuttgart.de`, `/v1`
  appended), `LLM_API_KEY`, `LLM_MODEL` (`qwen4-35b-a3b`), `LLM_FAST_MODEL`
  (`qwen4-35b-a3b`), `LLM_VISION_MODEL`, `EMBED_MODEL`, `RERANK_MODEL` (empty =
  feature off), `LLM_TIMEOUT` (300), `METADATA_LOOKUPS` (true), `METADATA_MAILTO`,
  `OPENALEX_API_KEY`, `EXTERNAL_MAX_SENTENCES` (10), `EXTERNAL_MAX_CHARS` (4000),
  `EXTERNAL_BUDGET_CHARS_PER_PAPER` (20000, per token per paper per 24 h),
  `VERIFY_WAIT_SECONDS` (60).
- `sqa_papers.db`: psycopg3 `ConnectionPool`, `connection()` context manager (dict_row,
  autocommit off, commit on exit), `run_migrations()` applies `sqa_papers/migrations/NNN_*.sql`
  in order, tracked in `schema_migrations`. `CREATE EXTENSION IF NOT EXISTS vector` in 001.
- `sqa_papers.jobs`: `enqueue(kind, payload, run_after=None) -> int`,
  `@handler("kind")` registry; `worker.run()` claims with `FOR UPDATE SKIP LOCKED`, retries
  3× with backoff. Worker imports handler modules `sqa_papers.ingest.handlers`,
  `sqa_papers.metadata` and `sqa_papers.access.verify` if importable.
- `sqa_papers.api.app:create_app()` auto-includes every module in `sqa_papers/api/routes/`
  exposing `router`. If `sqa_papers.mcp_server.build_mcp()` exists it returns
  `(asgi_app, lifespan)`; app mounts it at `/mcp` and combines lifespans.
- Auth (`sqa_papers.auth`): local accounts (argon2id), server-side sessions (sha256 of
  opaque cookie value stored), `deps.current_user` → `User(id, username, display_name,
  role)`; `deps.require_admin`; `deps.agent_principal` (Bearer `sqa_pat_<prefix>_<secret>`,
  hashed lookup, checks revoked/expired, updates last_used) → `Principal(user, token_id,
  scopes)`; `deps.require_scope("read"|"register"|"verify")`. Closed by default: every
  router must depend on one of these; a test walks all routes.
- API errors: JSON `{"detail": ..., "code": ...}`.

## Schema

`001_core.sql` (A): `users(id uuid pk default gen_random_uuid(), username unique,
display_name, password_hash, role text check in ('admin','member'), disabled bool, created_at)`,
`sessions(id_hash text pk, user_id, created_at, expires_at, last_seen_at)`,
`api_tokens(id uuid pk, user_id, name, prefix text unique, secret_hash, scopes text[],
created_at, expires_at, last_used_at, revoked_at)`, `audit_log(id bigserial, at, user_id,
token_id, tool, paper_id uuid null, item_key text null, chars_returned int, status text,
detail jsonb)`, `jobs(id bigserial, kind, payload jsonb, status queued|running|done|failed,
attempts int, run_after, locked_at, error, result jsonb, created_at, finished_at)`.

`002_papers.sql` (C): `papers(id uuid pk, ref text unique` — canonical key
`doi:10.xxx/yyy` (lower-case) | `arxiv:2401.01234` | `sqa:<ulid>`; `title, authors jsonb
[{name, orcid?}], year int, venue, abstract, doi, arxiv_id, state text check in
('registered','pdf_uploaded','processing','ready','failed'), confidential bool default false,
metadata jsonb, current_file_id uuid null, created_by uuid, created_at, updated_at)`,
`paper_aliases(alias text pk` normalised e.g. `doi:…`, `arxiv:…`, `s2:…`, `openalex:W…`,
`title:<normalised title>`; `paper_id, kind)`, `paper_files(id uuid pk, paper_id, sha256,
size, page_count, version int, status text queued|processing|ready|failed, error,
uploaded_by, uploaded_at, processed_at)`, `collections(id uuid, name, description,
owner_id, created_at, updated_at)`, `collection_editors(collection_id, user_id)`,
`collection_papers(collection_id, paper_id, bibtex_key, entry jsonb, added_by, added_at)`,
`paper_requests(id uuid, paper_id, user_id, token_id null, note, created_at,
fulfilled_at)`, `chats` and `reports` are later (M4).

`003_items.sql` (B): `items(id bigserial pk, file_id uuid, paper_id uuid, kind text check in
('page','section','paragraph','sentence','figure','table','equation','reference','caption'),
key text` — `page:5`, `sec:2.1` (or `sec:7` if unnumbered), `p:37`, `s:412`, `fig:3`, `tab:1`,
`eq:4`, `ref:12`, `cap:fig:3`; `unique(file_id, key)`; `parent_id, ordinal int, label text`
("Figure 3", "2.1 Related Work"), `text, locator jsonb` `{"page": 5, "rects": [[x0,y0,x1,y1],…]}`
in PDF points, top-left origin, page 1-based; `data jsonb` (table cells `{"rows": [[…]]}`,
`latex`, parsed reference `{authors,title,year,venue,doi,arxiv}`, figure `{"description"}`),
`section_key text)`; `item_links(src_id, dst_id, kind` `caption_of|cites|refers_to|in_section`);
`chunks(id bigserial, file_id, paper_id, section_key, text, page_from, page_to, item_ids
bigint[], tsv tsvector generated always as (to_tsvector('english', text)) stored,
embedding vector null)` + GIN index on tsv.

Public item address for agents and links: `<paper ref>#<item key>`, e.g.
`arxiv:2401.01234#fig:3`. Deep link: `{PUBLIC_BASE_URL}/p/<paper uuid>?item=<key>`. Item keys are
positional within one analysis; claim evidence keeps its quote and follows its sentence through a
re-analysis, and evidence whose sentence is gone is addressed `<paper ref>#lost:<old key>` (names no
item; `state: "lost"`, text and locator as cited) — see develop/ingest.md, "Re-analysing a file".

## HTTP API (prefix /api, session cookie unless noted)

> **Superseded 2026-12-11 → [REORG.md](REORG.md).** Removed: `/tokens` create/revoke/calls (now
> `/projects/{id}/tokens…`; `GET /tokens` is a read-only overview), all `/papers…`,
> `/collections…` and `/requests…` routes (now `/projects/{id}/papers…` and
> `/projects/{id}/related/search`, REORG §4). `papers.confidential` moved to `project_papers`.

- A: `POST /auth/login {username,password}` → user (sets cookie), `POST /auth/logout`,
  `GET /auth/me`, `POST /auth/password`; `GET/POST /users`, `PATCH /users/{id}` (admin);
  `GET /tokens`, `POST /tokens {name, scopes, expires_days?}` → `{token, secret}` (secret
  shown once), `DELETE /tokens/{id}`, `GET /tokens/{id}/calls` (audit rows); `GET /health`.
- C: `GET /papers?q=&state=&collection=&limit=&offset=`, `GET /papers/{id}`,
  `PATCH /papers/{id}` (title, confidential, …), `POST /papers` `{identifier}` (register),
  `POST /papers/upload` (multipart `file`, optional `paper_id`; auto-match by
  DOI/arXiv/title) → paper, `GET /papers/{id}/pdf` (range-capable), `GET /papers/resolve?identifier=`;
  `GET/POST /collections`, `GET/PATCH/DELETE /collections/{id}`,
  `POST/DELETE /collections/{id}/papers`, `POST /collections/{id}/bibtex/preview`
  (multipart or text) → rows `{key, title, identifier, match: existing|new|ambiguous,
  paper_id?, has_pdf}`, `POST /collections/{id}/bibtex/commit`, `GET /collections/{id}/bibtex`;
  `GET /requests?open=true`, count in `GET /requests/count`.
  Uploading enqueues job `ingest_file {file_id}`; registering enqueues `resolve_metadata {paper_id}`.
- D (UI-facing): `GET /papers/{id}/structure` (outline + figures/tables/equations/refs lists),
  `GET /papers/{id}/items/{key}` (item incl. locator), `GET /papers/{id}/items/{key}/image`
  (PNG crop, rendered on demand with PDFium at 150 dpi from bbox, cached under
  `DATA_DIR/crops`), `GET /papers/{id}/search?q=`.
- D (agents, Bearer token): REST mirror under `/api/v1/agent/*` and MCP at `/mcp` with the
  tools from PLAN §4. Every call writes `audit_log`. Confidential papers reach tokens only as
  capped excerpts (*since ADR 10: listed with metadata and BibTeX entry like open ones*). Excerpt caps + per-paper budget from config. `verify_claim` waits up to
  `VERIFY_WAIT_SECONDS`, otherwise returns `{job_id}`; `verify_status(job_id)`.

## Frontend (E)

> **Superseded 2026-12-11 → [REORG.md](REORG.md).** Routes are `/`, `/p/:projectId/…`, `/settings`, `/admin/users`
> and `/s/:token` (REORG §5); `/collections`, `/wanted` and the global library/paper routes are gone.

Copy and adapt from `sqa-thesis-platform/frontend` (Vue 3.5, Vite 8, TS 6, Tailwind 4,
shadcn-vue/reka, pinia, vue-router, vue-i18n DE+EN, pdfjs-dist, @lucide/vue). mpa
design tokens (desk/sheet/seam/panel-header, oklch, light/dark). Navigation in a left side rail (see CLAUDE.md, Design).
Dev server on 5173 proxies `/api` and `/mcp` to `127.0.0.1:8050`. Cookie auth
(`credentials: 'include'`), login view, 401 → login.
Routes: `/login`, `/` (Library), `/p/:id` (Paper: reader + structure panel), `/collections`,
`/collections/:id`, `/wanted`, `/settings` (profile, password, agent tokens with call log),
`/admin/users`. Chat/workbench later (M4).
