# Writing projects — plan (2026-12-11)

> **Structure changed 2026-12-11 → [REORG.md](REORG.md)** (wins where they disagree): references
> come from the project's own papers (Related work), not from linked collections or a global
> library; the manuscript is optional; tokens are created inside a project. Kept as written.

An Overleaf-style LaTeX editor inside SQA Paper Tool, tightly coupled to the paper library:
references come from collections, and claims in the text link to evidence items (sentences,
figures, tables) in related-work papers so a reader can check them. Contracts for the
parallel build: `docs/CONTRACTS-WRITING.md`. Schema: `migrations/005_writing.sql`.

## 1. Decisions (2026-12-11, do not re-ask)

| Topic | Decision |
|---|---|
| Live editing | Real-time multi-user editing with presence (Yjs CRDT). |
| Claim links | Hybrid: every `\cite` site can become a *citation claim* with evidence items; free-standing claims anywhere. Anchored stand-off (not inline macros), live via Yjs sticky positions, fuzzy re-anchoring after external edits; mirrored into the repo as `.sqa/claims.json`. `.tex` stays clean. |
| Share links | Three link types: **view** (read, PDF/zip download, git clone), **comment** (also comment) and **edit** (also edit, git push). Revocable, audit-logged, guests give a display name. |
| Agent edits | The **in-platform agent proposes** edits (suggestions you accept/reject per change). **External agents** (MCP/REST token with `projects:write`) edit directly; every edit is attributed and in git history. |
| References | Project links to collections; the platform generates a read-only `sqa-refs.bib` with keys that never change once assigned. User `.bib` files keep working and are matched to library papers (DOI → arXiv → title). Unknown `\cite` keys get a quick-fix (add paper / register). |
| TeX | TeX Live 2026 **full**, pinned by digest (`texlive/texlive@sha256:4817e449…`, pulled 2026-12-14, latest-full of 2026-12-13), latexmk, pdf/xe/lualatex, biber + bibtex, synctex, texcount. |
| Licenses | The tool stays Apache-2.0 (docs/develop/licensing.md, 2026-12-12): no AGPL/GPL in our code or linked dependencies (no Overleaf code, no `codemirror-lang-latex` ≥0.5 or any Overleaf-derived lezer grammar). No GPL in the browser. GPL is fine server-side as separate programs (git, TeX Live, latexmk). LaTeX Workshop (MIT) may be ported with attribution; its `data/packages/*.json` (derived from GPL TeXstudio cwl) must **not** be used. |

## 2. Architecture

```
 browser (Vue)                                    API process(es)                    worker
 ┌──────────────┐  ws /api/projects/{p}/ws/{f}  ┌─────────────────────┐         ┌─────────────┐
 │ CodeMirror 6 │◀────── y-websocket ──────────▶│ rooms (pycrdt)      │         │ git snapshot│
 │ + yCollab    │                               │  ▲ LISTEN ydoc      │         │ push apply  │
 │ math preview │  REST /api/projects/...       │ projects/files/refs │  jobs   │ reanchor    │
 │ pdf.js+synctex│◀────────────────────────────▶│ builds, comments,   │────────▶│             │
 └──────────────┘  SSE  /api/projects/{p}/events│ claims, suggestions │         └─────┬───────┘
 git client ──── /git/<slug>.git (smart HTTP) ─▶│ git http-backend    │               │
                                                └───┬──────────┬──────┘               │
                                    ydoc_updates,   │          │ HTTP (internal)      │
                                    NOTIFY ydoc     ▼          ▼                      ▼
                                              Postgres     compiler (TeX Live full, bwrap,
                                                            latexmk, warm dirs, no egress)
                                    bare repos: DATA_DIR/git/<project_id>.git
```

- **Source of truth for text = Yjs documents in Postgres.** One Y.Doc per text file, root
  `Y.Text` named `content`. Every change (browser, agent, git push, system) is a Yjs update
  appended to `ydoc_updates` and announced with `NOTIFY ydoc '<file_id>:<id>'`. Live rooms in
  any API process apply updates they did not produce. Because CRDT updates commute, the
  worker and several API replicas can write safely; no sticky routing needed.
- Server-side edits (agent accept, external agent, git push, restore, managed bib) go through
  `ydocs.service` which turns a target text into a minimal diff (diff-match-patch) so anchors,
  comments and claims survive.
- **Binaries** (images, PDFs, fonts) are blobs (`blobs.put`), not CRDT.
- **Git** is a projection: a debounced snapshot job commits the live state to a bare repo
  (git plumbing, no working tree) with the editing users as authors; named versions are tags.
  `git http-backend` serves clone/fetch/push. Push is fast-forward only on `main`; before
  serving any git request the project is snapshotted synchronously so clones see the live
  state; after a push a job applies `old..new` as diffs into the Y.Docs (three-way with the
  live text) and re-anchors annotations.
- **Compile** runs in a separate `compiler` container (TeX Live full + a tiny Python HTTP
  service): per-project warm directory, changed files only, `latexmk -synctex=1
  -interaction=nonstopmode -file-line-error`, `-shell-restricted` (only `latexminted`, for minted; changed 2026-12-12), `openin_any=p`,
  `openout_any=p`, under `bwrap` (no network, only the project dir writable) + `prlimit` +
  timeout. Artifacts (PDF, synctex.gz with project-relative paths, log) are stored as blobs
  on a `project_builds` row; the log is parsed (port of LaTeX Workshop's latexlog/bibtexlog/
  biberlog parsers) into diagnostics.
- **SyncTeX** in the browser: port of LaTeX Workshop's synctex-js (MIT, keep header) on the
  `.synctex.gz` of the build (DecompressionStream) → forward (source→PDF highlight) and
  inverse (double-click PDF → source line + column via selected text) search without round
  trips.
- **Anchors** (comments, claims, suggestions): Yjs sticky positions (start/end) + TextQuote
  (quote, 32-char prefix/suffix) + position hint. Resolve: sticky → verify quote similarity →
  fuzzy search same file → whole project → orphaned (shown in an "Orphaned" list with the
  original quote, re-attachable). Quote/prefix/suffix refresh after every good resolve.
- **LaTeX editing** (the visual mode was dropped on 2026-12-11: a decoration layer is nothing
  like Overleaf's rich text and no permissive open-source one exists): highlighting with
  `@codemirror/legacy-modes` stex (MIT), parsing with `@unified-latex/unified-latex-util-parse`
  (MIT) in a debounced worker pass for outline, completion and the KaTeX math hover (project
  macros incl. optional arguments and `\def`); our own BibTeX stream mode for `.bib`; browser
  spell checking of prose only (`settings.spell_lang`); image paste/drop into `figures/`; a math
  symbol palette.

## 3. UI

`/w` project list (rows). `/w/:id` editor, `/s/:token` guest editor:

- The app's side rail stays on the left (icons only in the editor); on top a slim project bar: title, compile button (+ auto-compile
  toggle, engine/main file menu), status pill (errors/warnings count), layout switch
  **Source | Both | PDF** (resizable split, remembered), share, history, download (PDF, zip),
  git clone info, presence avatars.
- Left: file tree (create file/folder, upload, drag-move, rename, delete; generated files
  marked read-only), outline below it.
- Centre: tabs (several files open; dirty-free because live), CodeMirror editor with math
  symbol palette, lint gutter from the last build, comment/claim highlights, suggestion diff
  decorations.
- PDF pane: pdf.js viewer (existing), double-click → source; "show in PDF" (Ctrl+Enter/
  button) highlights the synctex rectangle.
- Bottom/side **Problems** panel: errors, warnings, bad boxes grouped by file, click to jump;
  raw log view; "first error" shortcut.
- Right side panel (tabs): Comments, Claims, Review (suggestions), References, Chat (project
  agent), History.
- Claims panel: all claims with status pills (unchecked/supported/partial/unsupported/
  contradicted), evidence previews (sentence text, figure crop), "verify", "open in reader",
  "unlinked citations" (cite sites without evidence) with one-click evidence suggestions.
  (Built differently: the claims live in the rail's **Claims** area, unlinked citations as its filter
  *Citations without claim*; docs/guide/verifying-claims.md.)

## 4. Agents

- **In-platform project chat** (existing LangGraph engine with `chats.project_id`): tools
  list/read/search project files, diagnostics, compile, `propose_edit` (→ suggestion, never a
  direct write), claim evidence lookup/attach, plus all existing library tools. Answers cite.
- **External agents** (token scopes `projects:read`, `projects:write`, `git`): MCP/REST tools
  `list_projects`, `list_project_files`, `read_project_file`, `write_project_file`,
  `edit_project_file` (exact find/replace), `compile_project`, `get_project_diagnostics`,
  `list_project_claims`, `add_claim_evidence`, `cite_item` (key + `\cite` + claim with evidence in one call). Direct edits, origin `token`, audit-logged.
  The paper-exposure caps still apply to every library tool.

## 5. Milestones

| | Content |
|---|---|
| W0 | Schema, contracts, deps, compiler image (this doc) |
| W1 | Projects + files + live docs + editor shell + compile + PDF + problems + downloads |
| W2 | Git bridge (snapshot, clone/push, history/restore) + share links + guests |
| W3 | References (managed bib, matching, completion, quick-fix) + claims + comments |
| W4 | Synctex both ways, outline, autocomplete, math preview (visual mode dropped 2026-12-11) |
| W5 | Agents (suggestions + review UI, external tools), docs EN/DE, e2e, security review |
