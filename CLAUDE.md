# SQA Paper Tool

Internal multi-user platform for related-work analysis. Papers (DOI / arXiv / internal
`sqa:` id) are analysed once into citable items (sections, sentences, figures, tables,
equations, references). External agents use them through MCP/REST with project tokens
(non-confidential papers whole, confidential ones only as capped excerpts); the built-in agentic chat works over a project's papers and
cites every claim so it can be checked in the reader. The **project** owns everything (related
work, optional manuscript, chats, reports, claims, comments, tokens); outside projects there are
only the project list, settings and admin.

- Developer docs: `docs/develop/` (start at `architecture.md`, `data-model.md`); decisions: `docs/develop/decisions/` (ADRs).
- Design reference: mpa-corpus. Code reuse source: `../sqa-thesis-platform`.

## Layout

| Path | What |
|---|---|
| `backend/` | Python package `sqa_papers` (FastAPI, LangGraph, psycopg3, FastMCP), uv, Python 3.14 pinned (`.python-version`; 3.15 breaks Docling deps); CLI `sqa-papers serve\|worker\|migrate\|create-admin\|reanalyse\|export-project\|import-project` (`serve` runs `migrate` first; `migrate` waits for the DB and bootstraps the first admin from `ADMIN_USERNAME`/`ADMIN_PASSWORD`) |
| `backend/src/sqa_papers/migrations/NNN_*.sql` | Numbered SQL migrations (Postgres + pgvector); never edit an applied one, add a new file |
| `backend/src/sqa_papers/ingest/` | PDF pipeline: GROBID + Docling + PDFium (`sqa_papers/pdf.py`, the one PDF reader) → items, links, chunks |
| `backend/src/sqa_papers/access/`, `mcp_server.py` | Item access, search, exposure caps/budget, audit, claim verification, MCP (one tool registry in `access/tools.py` for MCP and REST) |
| `backend/src/sqa_papers/chat/` | Built-in agent: LangGraph loop without checkpointer (history in `chat_messages`), citation registry, verification pass, SSE, report export (md/bib/LaTeX zip) |
| `frontend/` | Vue 3 + Vite + TS + Tailwind 4 + shadcn-vue/reka, pinia, vue-i18n (de/en), pdf.js |
| `infra/` | Dockerfiles, docker-compose, Helm chart `infra/helm/sqa-paper-tool` |
| `docs/` | VitePress, English only; `docs/agents/` = agent connection guides |

## Invariants

- **Nothing but identifiers and titles leaves the house.** Metadata lookups (Crossref,
  arXiv, OpenAlex) may send DOIs/arXiv ids/titles; PDFs, extracted text and figures never. A web
  link source sends only its URL, fetched by the worker under the SSRF rules (`sources/fetch.py`).
  GROBID consolidation stays off. All models run behind the institute llm-proxy.
  One exception (ADR 6, 2026-12-18): notification mails and Rocket.Chat DMs to regular project
  members carry the text of the comment, suggestion or claim (never paper content).
  Second exception (ADR 8): a project archive (`projects/archive/`, docs/develop/project-archive.md) is
  a whole-project download by an owner, confidential papers included, written to `audit_log`. Every
  table that reaches `projects` is in its table list or excluded with a reason
  (`test_every_project_table_is_exported_or_excluded_with_a_reason.py`).
- **Agent tokens and share-link guests never get a confidential paper's PDF or full text**
  (ADR 10; `access.visibility.whole_paper_allowed`).
  A paper the token's project holds non-confidentially: full text, PDF and figures, no caps or budget.
  A confidential project paper: only capped excerpts (`EXTERNAL_MAX_SENTENCES`, `EXTERNAL_MAX_CHARS`,
  per-user per-paper 24 h and lifetime budget; claim evidence text in `list_project_claims` is charged
  too), single figures/tables, and answers of `ask_paper` (always, no budget: the server's model says in
  its own words what the paper says; a request for the text is refused and copied wording cut,
  `access.ask`, `access.wording`); no PDF, no full text, nothing that reassembles it. Everything else
  about it (existence, metadata, BibTeX entry in every `sqa-refs.bib`, claims and evidence addresses,
  checker results) is visible to tokens and guests. Guests read no paper's content at all (no reader,
  no excerpts, no item text, no checker rationale). Every token call is written to `audit_log`. An
  uploaded PDF without a confirmed public identifier starts confidential (identifiers found inside
  the PDF are only suggestions), and so does a paper an agent token adds without uploading its PDF
  itself; only members flip the flag.
- **Each project owns its paper rows** (ADR 3 §2, `papers.project_id`, triggers in migration 020): no
  write from one project changes what another sees; only the analysis of byte-identical files is
  reused across projects (copied by sha256).
- **Every claim cites a location.** Item address `<paper ref>#<item key>`
  (e.g. `arxiv:2401.01234#fig:3`); locators are `{page (1-based), rects}` in PDF points,
  top-left origin. Answers without evidence are worthless. Citations carry the file version.
- **The extracted text layer is the truth.** VLM output (figure descriptions, OCR
  fallback) is stored as separate data and never overwrites it.
- **Closed by default.** Every route depends on a gate from `sqa_papers.api.deps`:
  `current_user`, `require_admin`, `agent_principal` + `require_scope`, `agent_or_user` (only the
  static agent guide, `GET /api/v1/agent/guide`), or `public` (only
  health, login/logout, `/api/auth/config`, the OIDC login/callback, the code exchange of git's browser
  sign-in `/api/git/signin/token` (ADR 13) and the signed one-click
  notification unsubscribe `/api/notify/unsubscribe`). A test walks all
  routes via `sqa_papers.api.app.api_routes(app)` (FastAPI 0.167 hides `APIRoute`s inside
  included routers).
- **Sign-in** (docs/develop/auth.md): `AUTH_MODE` local (dev/test) | oidc (Keycloak;
  `EMERGENCY_LOCAL_ADMIN` reopens passwords for local admins) | both. The Helm chart's `auth.mode`
  picks it and stays `oidc` by default; `local` is for an install with no realm and will not render
  without `secret.adminPassword`. Transport
  fails closed: `APP_ENV=production` (default) needs https and Secure cookies; plain HTTP only with
  `APP_ENV=development|test` plus `ALLOW_INSECURE_HTTP=true` (`scripts/dev.sh` sets both).
- Agent tokens are created inside a project and see only that project's papers and files; they
  act as their owning user; the secret is shown once and stored hashed. **Personal git tokens** (ADR 13,
  `auth/git_tokens.py`) are the other kind: one person, all their projects, only `/git/`, always expiring.
- **Apache-2.0, kept permissive** (docs/develop/licensing.md): no AGPL or GPL in our code or in
  anything linked into it (Python packages, the npm bundle); guard `sqa_papers/licenses.py` (CI test
  and release image check). Every PDF is read through `sqa_papers/pdf.py` (PDFium, never PyMuPDF).
  Separate programs and data in the images (TeX Live, Ghostscript, git, fonts) may be GPL/AGPL,
  unmodified; the compiler image lists its AGPL components with source addresses
  (`compiler/third-party-notice.sh`).
- **Agent parity.** Every writing capability a project member has in the UI is also available to
  project-token agents (MCP + REST from `access/tools.py`), unless docs/develop/agent-parity.md lists
  it as deliberately excluded with a reason (table: `access/agent_parity.py`). A new UI capability
  ships with its tool, its matrix row and its guard in the same commit
  (`test_every_writing_route_is_reachable_by_agents_or_listed_as_excluded.py`).

## Conventions

- English for everything code-related (identifiers, comments, commits, SQL, Markdown).
  German only as content: i18n catalogues, prompts.
- UI strings only via vue-i18n; every key exists in `de` and `en` (parity test).
  Docs are English only (`docs/`); the UI stays bilingual.
- Tests are guards named as sentences (`test_confidential_hides_only_the_pdf_and_full_text_from_tokens_and_guests.py`,
  `tooltipAroundTrigger.test.ts`). Test file names are unique across the repo. When a rule
  changes, its guard and its docs change in the same commit.
- Functions stay at roughly 50 lines or less; no copy-paste duplication.
- Python: ruff, line length 110; pytest. Frontend: vitest, vue-tsc; Playwright e2e run locally.
- The `ingest` extra (Docling) lists `torch`/`torchvision` so uv takes CPU wheels; CI runs
  without Docling, so tests that need it must skip themselves.
- Item keys beyond the contract: `sec:abstract`, `sec:references`, unnumbered formulas
  `eq:u<n>`, repeated keys get a `-2` suffix. Keys are positional within one analysis: claim evidence
  stores its quote and follows its sentence through a re-analysis; evidence whose sentence is gone is
  `lost:<old key>` (names no item) — docs/develop/ingest.md, "Re-analysing a file".
- Design rationale goes on the matching `docs/develop/*` page, not into a dated log. A decision that
  needs sign-off before code is an ADR, `docs/develop/decisions/NNNN-*.md` (status proposed →
  accepted); once built, its outcome is described on the matching page.
- Secrets: never read, print or copy key files (`../key*`, `*-donotuse`, `litellm-access.md`)
  or `.env`. `.env.example` documents every key without values.

## Design

- mpa-corpus tokens (oklch, light/dark binary): `--desk` ground, content on `.sheet`
  surfaces, `--seam` between shell surfaces, `--panel-header` bands; depth, not drawn borders.
- **Rails**, on the desk, no border; icons only, always: names appear as
  tooltips on hover/focus, never as text in a rail; the active item is marked by its background
  only (no indicator bar), focus by a ring inside the square (`RAIL_FOCUS`; the list clips an outer one). 48 px wide, every item (account too) a 40 px square with a
  centred icon (`RAIL_*` in `nav.ts`); the logo cell is 40 × 36, the height of the **top bar**
  (`TOP_BAR`, layout/topBar.ts) every shell page starts with, so logo, title and bar share a
  centre line and the sheets start with the first rail item (docs/develop/architecture.md). Outside a project the **app rail** (`AppRail`): logo,
  Projects, Admin; bottom: settings gear, account. Inside a project the **project activity bar**
  (`ProjectRail`): Files (+ outline), Search & replace, Review, Literature, Claims, Chat,
  Git & history, Share & members, Sources; bottom: project settings gear, settings gear, account (logo = back to projects).
- **Settings are dialogs, not pages** (2026-12-11; `components/settings/`, `dialogQuery.ts`):
  global settings (Account, Notifications, Appearance = theme + language, Git access, Agent tokens, About = version + licences) at `?settings=<section>`
  over any page, project settings at `?projectSettings=<section>`; language and theme live only
  there, never in the rail.
  Files, Search, Review, Literature (compact list + add), Sources (compact list + add), Git & history and Share open a resizable
  side panel; clicking the active item toggles it (VS Code). Share-link guests (`/s/:token`) get
  the same shell with a reduced rail; no rail on `/login`. Comments, claims and suggestions are the
  rail's **Review** panel (after Search, a count badge; ADR 11), not a column beside the editor or
  the PDF; in *This file* and the *PDF* layout its cards sit level with their passages, *Document*
  lists rows by file. Pages keep a slim header.
  The logo is drawn only by `AppLogo`.
- **No product name in the UI** (2026-12-11): the mark alone (teal #14b8a6 → blue #3b6cf6
  squircle, LaTeX braces around an anchored point) in rail, login, favicon; tab titles are the
  area name. "SQA Paper Tool" stays the internal/repo name; the installed app (manifest) is called
  "SQA Paper" (2026-12-18). The mark's gradient is the only gradient allowed.
- Lists are rows with dividers, never card grids. Slim headers. Pills for badges. Lucide
  outline icons. No gradients, heavy shadows, emojis.
- **List rows** (VS Code lists): focus = 1 px inset ring in `--ring` over the full row (`row-focus`
  in `index.css`; never the 3 px control ring on a row or its main link); arrows move
  (`useRowListKeys`, `lib/rowList.ts`: one tab stop per list, ↑/↓, Home/End, Enter/Space open;
  rows marked `data-row`, inner main link `data-row-main`). Hover actions overlay the row's end
  and never cover a keyboard-focused title (they show once Tab reaches them). The file tree keeps
  its own keys (`treeKeys.ts`) with the same look.
- **Tabs are floating pills** (`ui/tabs/pill.ts`; editor file tabs and every `Tabs` switch): the
  active tab a rounded pill in the sheet colour with a hairline edge on the header band, never
  joined to the surface below; inactive tabs muted text, a fainter pill on hover; no indicator
  bars. Segmented switches (`Segmented.vue`) stay segmented.
- **Back/forward** (`NavHistoryButtons`, `ArrowLeft`/`ArrowRight`) at the left of the project top bar before its name; one per-project history, API `useNavHistory()` (docs/develop/navigation-history.md).
- Hints are reka tooltips, never a native `title`.
- **Mobile shell** (ADR 7, docs/develop/architecture.md "Mobile shell"): below 768 px
  (`useViewport`, `html.phone`, the `phone:` variant) a project has a bottom tab bar PDF · Review ·
  Literature · Chat · More instead of the rail, icons only, names on long-press. Threads, menus,
  citations and settings open as `ui/sheet` bottom sheets (a dialog layer). Phone screens reuse the
  desktop panel contents and routes. Controls are drawn at their compact desktop size, every tap
  target is at least 44 px (a hit area around the drawn box, index.css) and every hover affordance has a
  tap equivalent (guard `mobile-every-screen-fits-the-phone-and-every-target-takes-a-finger.spec.ts`).
  Source editing stays desktop-only.
- **No OS scrollbar anywhere** (hidden globally in `index.css`); every scroller shows the
  mpa-corpus bar (10 px track, `--border` thumb, fades in on hover/scroll, draggable). reka
  `ScrollArea` and `ScrollThumb` (textareas, PDF reader) draw it themselves; every other
  `overflow-auto` box (incl. popover lists) gets it from the one `ScrollThumbLayer` in `App.vue`,
  no opt-in; Monaco draws its own bar in the same look (10 px, `--border` slider).
  `scrollbar-none` = no bar at all (tab strips, rail).
- **Bars fit** (`components/layout/bar/`, docs/develop/architecture.md "Bars that fit"): a top bar
  or panel header stays one line at any width; its controls are `BarItem`/`BarAction` with a
  priority, a compact form and a menu form for "…" — never `flex-wrap` or fixed widths in a bar.
- **One stacking scale** (`--z-*` in `index.css`, `lib/layers.ts`, docs/develop/architecture.md
  "Stacking"): raised < sticky < scroll-thumb < panel < dialog < popover < tooltip < toast, used as
  `z-(--z-<layer>)`; each drawn scroll thumb stacks at its box's surface, so tooltips and popovers
  are always above page thumbs. Raw z-index only below `--z-scroll-thumb`
  (`theStackingScaleKeepsTooltipsAndPopoversAboveScrollThumbs.test.ts`).
- **No plain browser form controls**: selects, numbers, checkboxes, radios, text fields come from
  `components/ui` (`Select`, `NumberInput`, `Checkbox`, `Switch`, `RadioGroup`, `Input`, `Textarea`);
  the only native `<input>` is the hidden file picker (`noPlainBrowserFormControlsOutsideTheUiKit.test.ts`).
- Every editable area (inputs, textareas) looks like the regular `Input`
  (border, radius, padding, focus ring). Parallel bars across columns share one height.
  Exception: the code editor (Monaco) fills its pane edge to edge, no frame in the sheet.
- Motion only via the named roles in `motion.css`.

## Development

```bash
scripts/dev.sh            # postgres + grobid (compose dev), migrate, API :8050, worker, Vite :5173
scripts/dev-stop.sh
cd backend && uv sync && uv run pytest && uv run ruff check
cd frontend && npm install && npm run test && npx vue-tsc -b
cd docs && npm install && npm run dev
```

`LLM_PROVIDER=mock` (default) runs everything offline; the user fills `LLM_API_KEY` in `.env`.

## Git

Commit straight to `main`, no feature branches; push only when asked. End commit messages
with `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`.
