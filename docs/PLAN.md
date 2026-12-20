# sqa-paper-tool — plan (draft, 2026-12-10)

> **Structure changed 2026-12-11:** the project now owns everything (related work, optional
> manuscript, chats, reports, tokens); collections, the global library, the Wanted PDFs inbox,
> global chat/reports and user-wide tokens are gone. See [REORG.md](REORG.md), which wins where
> this plan disagrees. The plan below is kept as written; §10 rows that no longer hold are marked.

Internal multi-user platform for related-work analysis. Papers are ingested once,
analysed into addressable pieces (sections, sentences, figures, tables, equations,
references), and then used by (a) external agents through MCP/REST without ever
receiving the whole paper, and (b) a built-in agentic chat over paper collections
whose every claim cites a verifiable location.

Design and architecture reference: mpa-corpus (`mpa-corpus-main (1).zip`). Code reuse
source: `sqa-thesis-platform` (same author, same stack).

Status: **decisions recorded (§10), 2026-12-10.** Product name: **SQA Paper Tool**.

---

## 1. Concepts

| Concept | Meaning |
|---|---|
| **Paper** | One work. Canonical key = DOI, else arXiv id, else internal id (`sqa:<ulid>`). Aliases table maps all known ids (DOI, arXiv, S2, OpenAlex, BibTeX key) to one paper. Shared across all users. |
| **Paper state** | `registered` (id known, no PDF) → `pdf_uploaded` → `processing` → `ready` / `failed`. A paper can exist without a PDF (metadata only). |
| **File** | A PDF version of a paper (sha256-deduplicated). Re-upload = new version; citations carry the version. |
| **Item** | Addressable piece of a paper (mpa "everything is an item"): `section`, `paragraph`, `sentence`, `figure`, `table`, `equation`, `reference`, `page`. Each has a stable id (`<paper>/fig/3`, `<paper>/s/412`) and a locator `{page, rects[] in PDF points, top-left origin}`. Links: `caption_of`, `cites` (sentence → reference), `refers_to` (sentence → figure/table). |
| **Collection** ("group") | A named set of papers (mpa "project"). Created manually, from BibTeX, or by an agent. Membership is shared paper rows, so a paper is analysed once. |
| **Request** | An agent's (or user's) ask for a paper that has no PDF yet → appears in the "Wanted PDFs" inbox until someone uploads it. |
| **Agent token** | Secret for an external agent; belongs to a user, has scopes, is revocable, logged. |
| **Chat / Report** | Built-in agent conversation scoped to a collection (or papers); a report is a saved Markdown document produced by the agent, with citations kept live. |

## 2. Architecture

```
            ┌──────────── nginx (SPA + /api + /mcp) ────────────┐
 browser ──▶│  Vue 3 SPA                                         │
 ext agent ─┼─▶ FastAPI backend ── /api (session cookie)         │
 (pi, …)    │     └─ /mcp  (FastMCP, Streamable HTTP, bearer)    │
            └──────────────┬─────────────────────────────────────┘
                           │ SQL                    HTTP
                  Postgres + pgvector        llm-proxy / ninfer (OpenAI-compatible:
                           │                   chat, vision, embeddings, rerank)
                  ingest worker(s) ── GROBID (Java, CPU)
                     Docling (in-process) + PDFium  
                  blob dir (PDFs, crops)
```

- **Backend**: Python 3.14, uv, FastAPI, LangGraph (reuse thesis-platform `agent/llm.py`,
  `sources.py`, `citations.py`, `compact.py`, `engine.py`, SSE protocol).
- **DB**: Postgres 17/18 + pgvector + tsvector, RRF fusion in SQL (see Q1). Raw SQL like
  both reference projects, but with numbered SQL migration files instead of `ensure_schema`.
- **Jobs**: `jobs` table + `SELECT … FOR UPDATE SKIP LOCKED`; separate `worker` process
  (same image). No Redis/Celery.
- **Frontend**: Vue 3.5, Vite 8, TS 6, Tailwind 4, shadcn-vue/reka, pinia, vue-router,
  vue-i18n (DE/EN), pdfjs-dist 6.5, @lucide/vue, remark + KaTeX. Copy the thesis-platform
  `components/pdf/*`, `components/chat/*`, `lib/*` and the mpa token set (`index.css`
  desk/sheet/seam, motion roles, `.design-sync` conventions).
- **Deploy**: docker-compose (backend, worker, frontend/nginx, postgres, grobid) + GitHub Actions (images and chart on GHCR)
  as in thesis platform; Helm later if wanted.

## 3. Ingestion pipeline (worker)

1. **Hash + store** PDF; PDFium (pypdfium2): page count, text layer check, page sizes.
2. **GROBID** (`processFulltextDocument`, `segmentSentences=1`,
   `teiCoordinates=s,head,ref,biblStruct,figure,formula`, **consolidation off**):
   header metadata, abstract, section heads, sentences with coordinates, bibliography,
   in-text citation callouts → `cites` links.
3. **Docling** (standard pipeline): section tree, figures + tables with bbox and caption,
   TableFormer cell structure, formula → LaTeX. OCR engine for pages without text layer
   (Docling's RapidOCR/Tesseract; VLM OCR such as PaddleOCR-VL only as optional fallback).
4. **Align**: GROBID sentences ↔ Docling items by page + bbox overlap; normalise all
   coordinates to top-left PDF points. Sentence = smallest citable unit.
5. **Figure/table crops**: rendered on demand from bbox (PDFium, cached), not stored up-front.
6. **Optional VLM description** of each figure (local vision model) → separate item text,
   never overwrites the extracted text (mpa rule).
7. **Index**: chunks (section-aware, ~1–2k chars) + sentences → tsvector + embeddings;
   paper-level embedding of title+abstract for "similar papers".
8. **Metadata resolution** (if allowed, Q2): DOI/arXiv → Crossref/arXiv/OpenAlex for
   canonical metadata; references resolved to DOIs where possible → "cited papers not yet
   in the library" suggestions.

Re-running a step is idempotent per (file version, step, step version).

## 4. External agent interface (MCP + REST, same service layer)

Auth: `Authorization: Bearer sqa_pat_…` (hashed in DB, per user, scopes `read`,
`register`, `verify`; expiry; last-used; audit log of every call). MCP via FastMCP 4.x
mounted at `/mcp` (stateless Streamable HTTP, spec 2026-07-28 + 2025-11-25 clients).
REST mirror at `/api/v1/agent/*` for scripts.

| Tool | Returns |
|---|---|
| `find_paper(id \| title \| bibtex)` | matches with state (`ready`, `registered`, …) |
| `register_paper(id, note?, collection?)` | paper row in `registered`, request in inbox |
| `paper_status(id)` | state, processing progress |
| `paper_overview(id)` | metadata, abstract, section outline, counts of figures/tables/equations/refs |
| `list_figures(id)` / `list_tables(id)` / `list_equations(id)` | ids, numbers ("Fig. 3"), captions, page |
| `get_figure(id, fig)` | PNG (MCP `ImageContent`, downscaled) + caption + page |
| `get_table(id, tab)` | structured cells (Markdown/CSV) + optional image + caption |
| `list_references(id)` / `get_reference(id, n)` | parsed bibliography, resolved DOI, "in library?" |
| `search_paper(id, query, k)` | top sentences/passages with item ids, section, page |
| `get_passage(id, item \| section, around?)` | a sentence or small window (capped, Q3) |
| `find_statement(id, text)` | locates a quoted sentence (fuzzy) → item id + page |
| `verify_claim(id, claim)` | `supported \| partially \| refuted \| not_found`, rationale, evidence quotes with item ids + deep link to the viewer |
| `search_collection(collection, query)` | cross-paper search (scoped by token owner) |

Every answer carries a `link` (`/p/<paper>#s/412`) so a human can verify in the reader.

**Claim verification**: retrieve (hybrid + rerank) within the paper → LLM judge with
strict JSON (evidence must be sentence ids from the candidate list) → code checks ids
exist and numbers in the claim occur in the evidence (mpa number check) → verdict.

## 5. Web UI (mpa-style workbench)

Left side rail (logo, areas, search, settings, language, theme, user menu) plus a slim
page header per page (decision 2026-12-11, replacing the earlier top-bar-only rule). Pages:

- **Library**: all papers, filters (state, collection, year, tag), upload/drag-drop
  (auto-match to registered papers by DOI/arXiv/title), row list (no card grids).
- **Wanted PDFs** inbox: registered-but-missing papers, who/what asked, OA link if known,
  drop a PDF on a row to fulfil it.
- **Collection**: paper list, BibTeX import (preview: matched / new / needs PDF /
  ambiguous), export BibTeX, "missing PDFs" filter, chats & reports of this collection.
- **Paper**: reader (pdf.js + highlight overlay) beside a structure panel with tabs
  Outline / Figures / Tables / Equations / References / Processing; click → jump +
  highlight; "copy citable link".
- **Workbench (chat)**: columns Sources | Chat | Reader (resizable, foldable). `[n]`
  citation pills with verdict colours → open reader at the sentence. Verification step
  after each answer (mpa). `#paper` mention, quote selection into chat.
- **Reports**: agent-generated Markdown with live citations, editable, export
  (Markdown+BibTeX first; LaTeX/DOCX later, Q9).
- **Settings**: profile, password, **agent tokens** (create, show once, scopes, revoke,
  last used, call log). **Admin**: users, jobs/worker status, models.

## 6. Built-in agent

LangGraph loop from thesis platform: tools = the MCP tools above (collection-scoped,
full text allowed internally) + `read_section`, `compare_papers`, `write_report`,
`ask_user`, scratchpad. Citation registry with stable `[n]` per chat, verification
pass with mend/strike, SSE streaming incl. reasoning, mock LLM for tests. Subagents
(parallel per-paper reading) for "related-work matrix" style tasks.

## 7. Auth & multi-user

Local accounts (argon2id), server-side sessions (opaque cookie), first account = admin,
admin creates users / invite link. Roles: `admin`, `member`. Papers + collections
visible to all members (Q5); chats/reports private unless shared. OIDC (Keycloak) can be
added later via the thesis-platform module. Closed-by-default gate + test that walks all
routes (mpa).

## 8. Milestones

| M | Content | Done when |
|---|---|---|
| M0 | Repo skeleton, compose, Postgres, migrations, local auth, users, agent tokens, CI, docs skeleton (EN+DE) | sign-in works, token can call `/api/v1/agent/ping` |
| M1 | Paper model, ids/aliases, upload, worker, GROBID+Docling pipeline, items, Library + Paper reader with structure panel | sample arXiv PDFs show figures/tables/sentences highlighted |
| M2 | MCP + REST agent tools, register → Wanted inbox → upload, audit log, verify_claim | pi connects via `mcp.json` and answers a question citing a figure |
| M3 | Collections, BibTeX import/export, metadata resolution, reference → library links | import a .bib, see missing PDFs, fulfil them |
| M4 | Workbench chat, citations + verification, reports | report over a collection with verifiable citations |
| M5 | Hybrid search tuning + rerank, similar papers, polish, deployment docs, e2e | deployed internally |

## 9. Conventions (from mpa / thesis platform)

English code/docs, DE+EN i18n with parity test, guard tests named as sentences, ruff +
pytest, vitest + vue-tsc, Playwright e2e locally, functions ≤ ~50 lines, no secrets in
repo, commits straight to main, push only on request.

## 10. Decisions (user, 2026-12-10)

| Topic | Decision |
|---|---|
| Database | Postgres + pgvector (+ tsvector, RRF) |
| Outbound metadata | Allowed: IDs/titles (never PDFs) to Crossref/arXiv/OpenAlex. GROBID consolidation stays off. |
| External exposure | Capped excerpts (~10 sentences or one subsection per request) + per-paper/per-token budget; figures, tables, verdicts always fine. *Superseded 2026-12-11 (below): caps and budget apply to confidential project papers only.* |
| Confidential papers | ~~Per-paper flag~~; invisible to external tokens, usable by internal chat. *Superseded 2026-12-11 → [REORG](REORG.md): per project paper (`project_papers.confidential`), never offered for reuse to other projects, also invisible to share-link guests.* *Since ADR 10 (2026-12-20): only the PDF and full text are protected; guests list confidential papers too.* |
| LLM | Institute llm-proxy (qwen-38-27B / qwen-38-flash-next). User puts `LLM_API_KEY` in gitignored `.env` themselves; mock LLM until then. *2026-12-12 (user): the gateway's `qwen4-35b-a3b` is the model for dev and production (same gateway, different key); dev reads its key from a file via `LLM_API_KEY_FILE` (never copied); embeddings `qwen-embed-4b`.* |
| Model roles | Embeddings, vision, reranker may exist — all optional, graceful degradation (keyword-only search, no figure descriptions, no rerank) |
| Hardware | CPU only for the worker (Docling + GROBID) |
| Audit | Full call log of every external-agent call (token, paper, item, size); visible to owner + admin; powers budget |
| Collections | ~~Visible to all, owner (+ added editors) edits~~ *Superseded 2026-12-11 → [REORG](REORG.md): no collections; each became a related-work-only project, papers are visible only to members of a project that holds them.* |
| Chats/reports | Private, shareable. *Since 2026-12-11 ([REORG](REORG.md)): they belong to a project and are shared with its members; no global chat.* |
| Tokens | ~~Token acts as its owning user~~; named, scoped, expiring, revocable. *Superseded 2026-12-11 → [REORG](REORG.md): created inside a project, the token acts as its user only in that project and sees only its non-confidential papers; user-wide tokens were revoked.* |
| PDF requests | ~~Shared "Wanted PDFs" web inbox for everyone, requester shown, count pill on the rail item~~; no email. *Superseded 2026-12-11 → [REORG](REORG.md): a paper without PDF is a project paper shown as "missing PDF" in the project's Related work.* |
| UI | Left side rail for the areas (2026-12-11; replaces "top bar, no left rail"): icons only with tooltips (no text, 2026-12-11); icon-only mark, no product name in the UI; slim page header; mpa colours/design language, DE + EN. *Since 2026-12-11 ([REORG](REORG.md)): an app rail outside projects (Projects, Settings, Admin) and a project activity bar inside one.* |
| Export | Markdown + BibTeX, plus LaTeX (`\cite` keys + .bib) |
| verify_claim | Blocks up to ~60 s, then returns a job id to poll |
| Deploy/Git | docker-compose + Helm chart from M0; GitHub Actions; commits on main, push only on request |
| No-DOI papers | Allowed with internal id `sqa:<ulid>`, merged when a DOI appears; BibTeX key as alias |
| Dev data | 5–10 open-access arXiv PDFs in a gitignored samples dir |
| Whole papers for agent tokens (2026-12-11) | Project-token agents may get a paper their project holds **non-confidentially** whole: full text (all items in reading order, paginated: `get_paper_text`), the PDF (`get_paper_pdf`, `GET /api/v1/agent/paper.pdf`) and figures, without caps or 24 h budget; every call stays in `audit_log`. **Confidential** project papers are reachable by tokens now, but only as capped, budgeted excerpts and single figures/tables: no PDF, no full text, no pagination that reassembles them. Share-link guests keep the old rule (confidential papers invisible); git clones, zip downloads and `sqa-refs.bib` read as a file stay the external view without confidential entries. The compiled manuscript PDF and its log may contain confidential bibliography entries; that is deliberate. Default (coordinator): a paper added by a public identifier (DOI, arXiv id) starts non-confidential, an uploaded PDF without a resolvable public identifier starts confidential; editors toggle it, tokens cannot. Amended 2026-12-18 (product owner): a paper an agent token adds without uploading its PDF itself starts confidential (docs/develop/ingest.md, "The confidential flag at the start"). Amended 2026-12-20 (product owner): a confidential paper whose public identifier (DOI, arXiv id) is confirmed keeps its entry in the external `sqa-refs.bib` (git, zips, tokens): it is published metadata, and builds outside the platform need it; without one (an `sqa:` id, identifiers only suggested from inside the PDF) it stays out; guests' own copies keep leaving out every confidential paper; PDF and text stay protected. *Superseded the same day by ADR 10 (docs/develop/decisions/0010-confidential-protects-the-pdf.md, product owner): "confidential" protects only the PDF and the full text; existence, metadata, every BibTeX entry (all copies of `sqa-refs.bib`, guests' included), claims and evidence addresses and checker results are visible to agent tokens and share-link guests; tokens get confidential evidence text charged to their excerpt budget; guests read no paper content at all.* Helpers: `access.visibility.whole_paper_allowed`, `Who.is_guest`; `project_papers.starts_confidential`. |
