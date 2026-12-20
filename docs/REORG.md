# Reorganisation: projects are the unit of everything (2026-12-11)

Supersedes the global library / collections / wanted / chat / reports areas. Read with
`docs/WRITING.md` and `docs/CONTRACTS-WRITING.md`; where they disagree, this file wins.

## 1. Decisions (user, 2026-12-11, do not re-ask)

| Topic | Decision |
|---|---|
| Naming | 2026-12-11: the area is called **Literature** (de: Literatur); identifiers and route paths keep `related`. |
| Unit | The **project** owns everything: related-work papers, manuscript (optional), chats, reports, claims, comments, tokens. |
| Global level | Outside a project only: **project list, settings, admin**. No global library, collections, wanted inbox, chat or reports pages. |
| Papers | A hidden shared store (`papers`, `paper_files`, items, chunks) deduplicates by DOI / arXiv / file sha256. Adding a paper that exists in the store (from another project, not confidential there) shows "This paper was already uploaded — use it?": one click links the existing PDF + analysis. The other project and the uploader stay invisible. Notes, claims, comments, keys stay per project. |
| Confidential | Per **project paper**: never offered for reuse to other projects, invisible to share-link guests. *Since 2026-12-11 (PLAN §10): agent tokens see confidential papers as capped excerpts only, non-confidential ones whole; an uploaded PDF without a public identifier starts confidential. Since ADR 10 (2026-12-20): the flag protects only the PDF and full text; guests list confidential papers too.* |
| Manuscript | Optional. New project = template (article, ieee, acm, lncs, beamer, thesis) **or** "related work only". A manuscript can be added later. Without one: no files/compile/PDF pane. |
| Rail | Inside a project the left rail is the project's activity bar: **Files (+ outline), Search & replace, Literature, Sources (ADR 2, list + source view), Claims (2026-12-11 as *Verify claims*, its own main view; 2026-12-20 renamed, it holds everything about claims), Chat, Git & history, Share & members**, bottom: project settings, global settings, account (the logo leads back to the projects). Icons only with tooltips, background-only active state. Outside a project: Projects, Admin; bottom: settings, account. 48 px wide, every item a 40 px square (2026-12-11). |
| Settings | **Dialogs, not pages** (2026-12-11): global settings (Account, Appearance = theme + language, Agent tokens read-only) via `?settings=<section>` over any page; project settings (General, Manuscript, Agent tokens, Archive and delete) via `?projectSettings=<section>` over the project. Language and theme are no longer rail buttons. |
| Literature | ONE view per project for everything paper-related: the project's papers (added, found by search, missing PDF = former "wanted"), add by DOI/arXiv/title search/BibTeX/PDF upload, reuse prompt, keys (managed `sqa-refs.bib`), reader. |
| Comments | A **Review panel** of the project rail (ADR 11, 2026-12-20; it replaced the Overleaf-style margin beside the editor): comments, claims and suggestions as a list beside the editor and the PDF; not a separate area. |
| Visual editor | Dropped (no good permissive implementation; Overleaf's is AGPL). |
| Agent tokens | Created **inside a project**, see only that project (papers, files, claims); tools need no project parameter. Existing user-wide tokens are revoked by the migration. |
| Migration | Real migration: each collection → a "related work only" project (members: owner = collection owner, editors = collection editors); chats/reports of a collection → that project; papers in no collection → a "Library (migrated)" project per uploader (requester for registered-only papers); writing projects get their linked collections' papers. |

## 2. Data model (migration `009_projects_own_everything.sql`)

- `projects.manuscript boolean NOT NULL DEFAULT true`.
- `project_papers (project_id, paper_id, added_by, added_at, source text CHECK IN ('upload','reuse','search','bibtex','agent','migrated'), confidential boolean NOT NULL DEFAULT false, note text NOT NULL DEFAULT '', PRIMARY KEY (project_id, paper_id))`. "Wanted" = a project paper whose paper has no ready PDF (`papers.state` registered/failed).
- `papers.confidential` → copied to every migrated `project_papers.confidential`, then dropped (or kept unused until 010).
- `chats.project_id`, `reports.project_id` NOT NULL after migration; `collection_id` columns dropped.
- `api_tokens.project_id uuid REFERENCES projects ON DELETE CASCADE` (NULL only for revoked legacy tokens).
- `project_bib_keys` stays (managed keys now come from `project_papers`, not collections). `project_collections`, `collections`, `collection_editors`, `collection_papers`, `paper_requests` dropped after conversion.
- `audit_log.project_id` filled for all paper access.

## 3. Access rules

- A user may see a paper (metadata, items, PDF, crops) iff they are a member of a project that holds it (any role); guests of a share link iff the link's project holds it (metadata only, never items, PDF or crops; *since ADR 10 confidential ones included*); tokens iff the token's project holds it — *since 2026-12-11 (PLAN §10) confidential ones included*: a non-confidential paper whole (full text, PDF, no caps or budget), a confidential one only as capped, budgeted excerpts. Audit stays for tokens (and guests).
- The lookup (`POST /api/projects/{id}/papers/lookup {identifier | sha256}`) answers `{exists, in_project, paper}` from the project's own papers only (ADR 3 §2, superseding the cross-project reuse lookup): every paper row belongs to one project, so nothing tells whether another project has the paper.
- Members of a project with role ≥ editor add/remove project papers and flip confidential (agent tokens never flip it); commenters/viewers read.

## 4. API (new / changed; all under a project unless noted)

- `GET /api/projects/{id}/papers?state=&q=` → project papers with paper metadata, state, confidential, note, key, counts (claims citing it).
- `POST /api/projects/{id}/papers` `{identifier | title}` → registers or links (`source`), returns the project paper + `reused: bool` (always false since ADR 3 §2); `POST …/papers/upload` (multipart PDF; the same bytes in the same project give that paper back, otherwise a new own row); `POST …/papers/bibtex/preview|import`; `PATCH|DELETE …/papers/{paper_id}` (confidential, note); `POST …/papers/lookup` (own project only).
- Paper reader/items routes become project-scoped: `/api/projects/{id}/papers/{paper_id}/structure|items|pdf|crop|search` (old global `/api/papers/*` removed).
- Search over related work: `GET /api/projects/{id}/related/search?q=` (hybrid search over the project's papers).
- Chats/reports: `/api/projects/{id}/chats…`, `/api/projects/{id}/reports…` (global routes removed).
- Projects: list/detail carry `manuscript` and `description`; `POST /api/projects {title, manuscript: false, description}` creates a related-work-only project (no files, template ignored); `PATCH /api/projects/{id} {manuscript: true, template}` (editor+) adds the template files and fills `sqa-refs.bib` from the project papers; `{manuscript: false}` only while the project has no files, else 409 `has_files` (files are never deleted implicitly).
- Tokens: `GET|POST|DELETE /api/projects/{id}/tokens` (members ≥ editor create; scopes as before); `GET /api/tokens` (global settings) lists the user's tokens across projects read-only.
- MCP/REST agent tools: resolve the project from the token; paper tools only see that project's papers (*since 2026-12-11 confidential ones too, capped; non-confidential ones whole*); `register_paper` adds to the project (missing PDF); project tools lose their project argument.
- Managed bib: `sqa-refs.bib` = all project papers (managed keys stable as before).

## 5. Frontend structure

- Routes: `/` project list; `/p/:projectId` project shell with child routes `files` (default when manuscript), `related` (default otherwise), `related/:paperId` (reader), `chat`, `chat/:chatId`, `reports/:reportId`, `history`, `share`; `/admin/users` and `/admin/projects` (pill tabs in the admin header); guests `/s/:token` (same shell, reduced rail). Settings are dialogs addressed by query (`?settings=…`, `?projectSettings=…`); the old `/settings[/<section>]` and `/p/:projectId/settings[/<section>]` redirect to them.
- Project shell: rail (activity bar) → side panel (Files tree + outline, Search, Review, Literature list, Git & history, Share & members) + main area (editor + PDF, or paper reader, or chat). Side panel and main area both resizable; side panel collapses when the active rail item is clicked again (VS Code behaviour).
- Remove: LibraryView, CollectionsView/CollectionView, WantedView, global ChatView/ReportsView routes (their components are reused inside the project).

## 6. Where the old panels go

- Right side panel of the editor disappears. Comments, claims and suggestions anchored in the
  text live in the rail's **Review panel** (ADR 11; filter: comments / claims / suggestions / all;
  resolved hidden by default).
- The **references** (keys, managed bib, unresolved keys + quick fix) become a tab of **Literature**.
  (2026-12-20: folded away. Keys show on the paper rows and in each paper's BibTeX; unresolved keys
  with their quick fix are warnings in the editor's Problems panel.)
  The project-wide claims overview (all claims, unlinked citations, orphans) was a tab there too
  until 2026-12-20; it is part of the **Claims** area now (filters, *Citations without claim*).
- **Project chat** is the Chat rail item (main area), reports open from the chat/related views.
- History, git clone info, versions → **Git & history** rail panel; share links + members →
  **Share & members** rail panel; engine/main file/auto-compile/spell language/tokens/
  danger zone → **project settings** (rail bottom, gear; a dialog since 2026-12-11).

## 7. Parallel-build ownership (reorg sprint)

| Stream | Owns |
|---|---|
| **R1 backend core** | `migrations/009_*.sql`, `papers.py`, `collections.py` (conversion, then remove), `bibtex.py`, `identifiers.py`, `metadata.py`, `ingest/handlers.py` (paper links), `access/{items,resolve,search,budget,common,audit}.py`, new `access/visibility.py`, `api/routes/{papers,collections,requests,items}.py` → new `api/routes/project_papers.py` (+ related search), tests `test_reorg_core_*` |
| **R2 backend agents** | `auth/tokens.py`, `auth/models.py` (Principal.project_id), `api/routes/{tokens,agent_v1,chats,reports}.py`, `access/tools.py`, `access/verify.py`, `mcp_server.py`, `chat/**`, `writing/**`, `projects/access.py` (token → project), `docs/agents/**`, tests `test_reorg_agents_*` |
| **R3 frontend shell** | `router.ts`, `App.vue`, `components/layout/**`, `views/{ProjectsView,ProjectShellView,AdminUsersView,LoginView}.vue`, `components/editor/{shell,tree,history,share,problems,pdf}/**`, `components/editor/*.vue`, `lib/writing/**`, `components/settings/**`, i18n `shell`/`editor`/`settings` |
| **R4 frontend related work** | `views/project/{RelatedWorkView,RelatedPaperView,ProjectChatView,ProjectReportView}.vue`, new `components/related/**`, `components/chat/**`, `components/paper/**`, `components/collections/**` (remove), `lib/api.ts`, `lib/chatApi.ts`, `lib/paper.ts`, `types.ts`, i18n `library`/`collections`/`chat`/`reports`/`pdf` |
| **R5 review margin** | `components/editor/annotations/**`, `lib/annotations/**`, i18n `annotations`; exported `ReviewMargin.vue` + `reviewMarginToggle` state for R3 to place beside the editor, until ADR 11 (2026-12-20) made it the rail's Review panel (`annotations/panel/`). Folded away on 2026-12-20: the references tab (into the editor's Problems panel, `editor/problems/UnresolvedCites.vue`) and the claims overview `annotations/ClaimsOverview.vue` (into the Claims area) |

Backend contract between R1 and R2: `sqa_papers.access.visibility` (R1) exports
`visible_paper_ids(conn, viewer) -> sql fragment/ids`, `can_see_paper(conn, viewer, paper_id) -> bool`,
`project_paper(conn, project_id, paper_id) -> dict | None`; a viewer is `{user_id, project_id,
external: bool}` (tokens and guests external). `access.tools.Viewer` gains `project_id` (R2 sets it
from the token). The R1 routes keep JSON shapes of the old paper routes where possible
(structure, items, crops) so R4 can reuse the reader components.
