# Parallel-build contracts — writing projects (2026-12-11)

> **Superseded in part 2026-12-11 → [REORG.md](REORG.md)** (wins where they disagree): references
> come from the project's own papers (`project_papers`), not from linked collections; tokens are
> created inside a project; the editor's right side panel became the review margin. Routes marked
> below were removed. Kept as history.
>
> **Superseded 2026-12-11 (editor):** CodeMirror 6 was replaced by **Monaco** (`monaco-editor` +
> `y-monaco`). The `@codemirror/*`, `@lezer/highlight` and `y-codemirror.next` dependencies and
> `components/editor/cm/` are gone; extensions became per-editor contributions
> (`EditorContribution` in `components/editor/monaco/types.ts`): `latexContributions` in
> `components/editor/latex/index.ts`, `annotationContributions` in
> `components/editor/annotations/index.ts`.

Read with `docs/WRITING.md` (plan + decisions), `CLAUDE.md` (conventions, invariants) and
`backend/src/sqa_papers/migrations/005_writing.sql` (schema — final; if you need a change,
add `006_*.sql` in your own stream and say so in your report). If you need something owned
by another stream, code against this contract and note gaps in your report — do not edit
their files. Nobody commits; the coordinator commits. Avoid full builds/e2e; run your own
unit tests and `ruff`/`vue-tsc` on what you touched.

Already done by the coordinator: deps installed (backend: `pycrdt`, `pycrdt-websocket`
(module `pycrdt.websocket`), `diff-match-patch`; frontend: `@codemirror/*` (state, view,
commands, language, legacy-modes, autocomplete, lint, search), `@lezer/highlight`, `yjs`
13.6, `y-codemirror.next`, `y-websocket`, `y-protocols`, `@unified-latex/unified-latex-util-parse`,
`@unified-latex/unified-latex-types`, `katex`). Need another dependency? Add it yourself with
`uv add` / `npm install` and name it in your report. Token scopes `projects:read`,
`projects:write`, `git` exist. Routes `/w`, `/w/:id`, `/s/:token` exist in `router.ts`.
i18n namespaces `editor` (E1), `latex` (E2), `annotations` (G) exist (empty catalogues).
Vite proxies `/api` (with websockets) and `/git`. Stubs exist for the frontend cross-stream
modules listed below. TeX Live image `texlive/texlive@sha256:4817e449593b3a0ae547200910a337721633926d5dbcd3116ec718e3be1f988d`
is pulled locally (has python3, bwrap, latexmk, synctex, texcount, biber).

## Ownership

| Stream | Owns |
|---|---|
| **A projects** | `backend/src/sqa_papers/projects/**` (store, access, share, events, materialize, templates, zip), `api/routes/{projects,project_files,share}.py`, `tests/test_projects_*.py` |
| **B live docs** | `backend/src/sqa_papers/ydocs/**`, `backend/src/sqa_papers/anchors.py`, `api/routes/ydoc_ws.py`, `frontend/src/lib/collab/**`, `tests/test_ydocs_*.py`, `tests/test_anchors_*.py` |
| **C compile** | `compiler/**` (service in the TeX image), `infra/**` (all compose/helm/nginx/Dockerfile changes, also for D's `/git` and the ws upgrade), `backend/src/sqa_papers/builds/**`, `api/routes/builds.py`, `scripts/**`, `.env.example`, `.github/workflows/**`, `tests/test_builds_*.py` |
| **D git** | `backend/src/sqa_papers/gitrepo/**`, `api/routes/{git_http,project_history}.py`, `tests/test_git_*.py` |
| **E1 editor shell** | `frontend/src/views/{ProjectsView,ProjectEditorView}.vue`, `frontend/src/components/editor/*.vue` + `components/editor/{context,shell,pdf,problems,tree,history,share}/**` (except files owned below), `frontend/src/lib/writing/**` (API client + types for A/C/D routes), `frontend/src/lib/synctex/**`, `i18n/locales/*/editor.ts`, AppHeader nav link to `/w` |
| **E2 latex** | `frontend/src/components/editor/cm/**` (incl. `index.ts` → `latexExtensions`, `OutlinePanel.vue`), `i18n/locales/*/latex.ts` |
| **F writing backend** | `backend/src/sqa_papers/writing/**` (refs, comments, claims, suggestions, sidecar, agent tools), `api/routes/{project_refs,project_comments,project_claims,project_suggestions}.py`, project tools in `access/tools.py` (append only), project-chat integration in `chat/**` (additive), `tests/test_writing_*.py`, `docs/agents/**` additions |
| **G annotations UI** | `frontend/src/components/editor/annotations/**` (incl. `index.ts` → `annotationContributions`, formerly `annotationExtensions`; the five panels), `frontend/src/lib/annotations/**` (API client for F's routes), `i18n/locales/*/annotations.ts`, token scope checkboxes in Settings |

## Backend service contracts (Python)

Common: `sqa_papers.db.connection()` (dict rows, commits on exit), `sqa_papers.jobs.enqueue`
/ `@handler`, `sqa_papers.blobs.put(bytes)->sha256` / `path_for(sha)`. Project ids are UUIDs.

### B — `sqa_papers.ydocs`
```python
@dataclass(frozen=True)
class Actor:                     # who caused an update (stored on ydoc_updates)
    origin: str                  # 'user'|'guest'|'agent'|'token'|'git'|'system'
    user_id: str | None = None
    token_id: str | None = None
    share_link_id: str | None = None

ydocs.service.create_text(conn, file_id, text, actor) -> None        # initial content of a new text file
ydocs.service.read_text(conn, file_id) -> str                       # current text (snapshot + updates)
ydocs.service.replace_text(conn, file_id, new_text, actor) -> int | None   # minimal diff, one update, returns ydoc_updates.id (None if unchanged)
ydocs.service.apply_edits(conn, file_id, edits: list[tuple[int, int, str]], actor,
                          expect: dict[int, str] | None = None) -> int   # (start, end, text) on current text; expect={start: old_substring} guard → ValueError on mismatch
ydocs.service.max_update_id(conn, project_id) -> int                 # for git_synced_upto / dirty tracking
```
Every write: INSERT into `ydoc_updates`, `UPDATE projects SET dirty_at = coalesce(dirty_at, now()), updated_at = now()`
(plus `builds.auto.SOURCES_CHANGED` for the automatic build, docs/develop/compile.md),
`NOTIFY ydoc, '<file_id>:<id>'`, and call `sqa_papers.projects.events.publish(conn, project_id, "doc", {"file_id": ...})` is NOT needed (rooms handle live sync).
Snapshot compaction is internal to B.

`sqa_papers.anchors` (B):
```python
anchors.create(conn, project_id, file_id, start, end) -> str        # anchor id; computes sticky bytes, quote, prefix/suffix(32), pos_hint
anchors.create_from_client(conn, project_id, file_id, rel_start: bytes, rel_end: bytes) -> str   # browser sends Yjs RelativePosition bytes
anchors.resolve(conn, anchor_id) -> dict                             # {id, file_id, path, start, end, quote, state, confidence}
anchors.resolve_many(conn, project_id, file_id=None) -> dict[str, dict]
anchors.reanchor_project(conn, project_id) -> dict                   # after git push / restore: fuzzy pass, returns counts
anchors.to_json(resolved) -> dict                                     # API shape below
```
Anchor API shape (in every comment/claim/suggestion): `{"id", "file_id", "path", "start", "end",
"quote", "state": "ok|fuzzy|orphaned", "confidence", "rel_start": b64|null, "rel_end": b64|null}`.
B guarantees Python `pycrdt.StickyIndex` bytes ↔ Yjs `RelativePosition` encoding interop (verify
with a test; if impossible, define a JSON form both sides use and document it here).

WebSocket: `GET /api/projects/{project_id}/ws/{file_id}` — y-websocket protocol (sync + awareness).
Browser: `new WebsocketProvider(wsBase + "/api/projects/" + pid + "/ws", fileId, doc, { params })`
with `params.share = <share token>` for guests. Auth: session cookie or share token (via
A's access resolver). Viewers/commenters receive updates but their doc updates are dropped.
Frontend (B) `frontend/src/lib/collab/`: `openYFile(projectId, fileId, opts?: {shareToken?, user:{name,color}}) -> {doc, ytext, provider, awareness, synced: Promise<void>, destroy()}`,
`relpos.ts`: `encodeRel(ytext, index, assoc?) -> string(b64)`, `decodeRel(doc, b64) -> number | null`.

### A — `sqa_papers.projects`
```python
@dataclass(frozen=True)
class ProjectViewer:
    project_id: str
    role: str                    # 'owner'|'editor'|'commenter'|'viewer'
    user: User | None            # None for guests
    token_id: str | None = None  # agent token
    share_link_id: str | None = None
    guest_name: str | None = None
    def actor(self) -> Actor: ...
    def can(self, min_role: str) -> bool: ...

projects.access.project_viewer(min_role: str)   # FastAPI dependency factory; path param `project_id`.
    # Accepts: session cookie (members, admins see all as owner? → NO: admins only if member),
    # share token (header X-Share-Token or query ?share=, role from link: viewer|editor; guest name header X-Guest-Name),
    # Bearer agent token with scope projects:read (viewer ops) / projects:write (editor ops) → acts as its user's membership role.
projects.access.viewer_for_ws(websocket, project_id) -> ProjectViewer   # same rules for websockets
projects.access.resolve_share_token(conn, token) -> dict | None
projects.events.publish(conn, project_id, type: str, data: dict) -> None   # NOTIFY project_events
projects.materialize.files(conn, project_id) -> list[dict]   # [{path, kind, data: bytes, file_id, generated}] (text via ydocs.read_text)
projects.store.get_file_by_path(conn, project_id, path) -> dict | None
projects.store.create_text_file(conn, project_id, path, text, actor, generated=None) -> dict
projects.store.write_binary(conn, project_id, path, data, actor) -> dict
projects.store.delete_file(conn, project_id, file_id) / rename(conn, project_id, file_id, new_path)
```
Role order: viewer < commenter < editor < owner. Share link roles (`share.LINK_ROLES`, CHECK widened
in migration 015): `viewer` (read, download, clone), `commenter` (also comment) and `editor` (also
edit, push). Comment needs `commenter`.

### C — `sqa_papers.builds`
```python
builds.service.compile(conn_factory, project_id, viewer) -> dict     # Build shape; synchronous (≤ COMPILE_TIMEOUT)
builds.service.latest(conn, project_id) -> dict | None
builds.logparse.parse(log_text: str, blg_text: str | None) -> list[dict]   # Diagnostic shape
```
Config (C adds): `COMPILER_URL` (`http://localhost:8060`), `COMPILE_TIMEOUT` (90 s),
`COMPILE_MAX_PROJECT_MB` (200). Compiler service API (internal, C defines fully).

### D — `sqa_papers.gitrepo`
```python
gitrepo.repo.path(project_id) -> Path                                # DATA_DIR/git/<project_id>.git
gitrepo.repo.ensure(project_id) -> Path
gitrepo.snapshot.snapshot(conn, project_id, message=None) -> str | None   # commit live state if dirty; returns sha
```
Calls (if importable) `sqa_papers.writing.sidecar.export_claims(conn, project_id) -> bytes | None`
to write `.sqa/claims.json` in each snapshot, and `sqa_papers.writing.sidecar.import_claims(conn,
project_id, data: bytes) -> None` when a push changes that file; after applying a push it calls
`sqa_papers.anchors.reanchor_project`. Jobs: `git_snapshot` `{project_id}` (debounce: enqueued
with `run_after = now()+GIT_SNAPSHOT_IDLE` (default 120 s) by D's own periodic sweeper in the
worker, which looks at `projects.dirty_at`), `git_apply_push` `{project_id, old, new}`.
Generated files (`project_files.generated`) are written to git but changes pushed to them are
ignored.

### F — `sqa_papers.writing`
`writing.refs.regenerate(conn, project_id)` rewrites `sqa-refs.bib` (generated text file via
`projects.store.create_text_file` / `ydocs.service.replace_text`, origin `system`) when linked
collections or keys change. `writing.sidecar` as above. Suggestion accept applies through
`ydocs.service.apply_edits(..., expect=...)`; a mismatch marks the suggestion `stale`.

## REST routes (all JSON, errors `{"detail", "code"}`; every route gated)

A projects:
- `GET /api/projects` → `[{id, slug, title, role, owner:{id,display_name}, updated_at, archived, tags,
  auto_archive_days, auto_archive_at, auto_archived_at}]` (`tags`: the caller's personal tags `[{id, name, colour}]`,
  nobody else's; `auto_archive_*`: automatic archiving, docs/develop/data-model.md)
- Personal tags, session only, outside the project prefix: `GET|POST /api/me/tags` (`{name, colour}`, colour
  `grey|blue|green|amber|red|violet`) · `PATCH|DELETE /api/me/tags/{id}` · `PUT /api/me/projects/{id}/tags`
  `{tag_ids}` (members only, else 404) → the project's tags (docs/develop/data-model.md)
- Notifications (docs/develop/notifications.md), session only: `GET /api/me/notifications?unread=&limit=&before=` →
  `{items, unread}` · `POST /api/me/notifications/read` `{ids}` | `{all: true}` → `{unread}` ·
  `GET|PUT /api/projects/{id}/notify-level` `{level: all|participating|mentions|off}` (the member's own; tokens and
  share links 403). Comments carry `mentions: [{id, username, display_name}]` · `GET /api/me/notify-channels` →
  `{channels}` · `PUT /api/me/notify-channels/{mail|rocketchat}` `{address?, cadence?, daily_hour?, timezone?,
  language?}` · `POST …/{channel}/confirmation` · `POST …/mail/confirm` | `…/rocketchat/verify` `{secret}` ·
  public `GET|POST /api/notify/unsubscribe?t=` (signed one-click unsubscribe)
- `POST /api/projects` `{title, template?: "article"|"ieee"|"acm"|"lncs"|"beamer"|"thesis"|"empty"}` → project · `GET|PATCH|DELETE /api/projects/{id}`
  (PATCH: `title, main_path, engine, settings, archived`; owner/editor; `auto_archive_days` 14–3650 or null = off:
  owner only, never tokens; DELETE owner). `settings` merges key by key
  (null removes a key); typed keys: `auto_compile` bool (absent = on), `spell_lang` `"off"|"en"|"de"`, `spell_words` list of
  ≤ 5000 words of ≤ 64 characters (the project dictionary; not counted in the 4 KB of the other settings)
- `POST /api/projects/{id}/spellcheck` `{lang: "en"|"de", words: [≤ 2000 words ≤ 64 chars], suggest?: true}` (viewer+,
  guests too) → `{lang, misspelled: [{word, suggestions: [≤ 5] | null}]}` (null = suggestion time ran out, ask again);
  503 `spellcheck_unavailable` without a dictionary · `POST /api/projects/{id}/spellcheck/words` `{word}` (editor+) →
  `{spell_words}` (atomic append, publishes a `project` event)
- `POST /api/projects/{id}/copy` `{title}` (members ≥ viewer, session only) → new project owned by the caller: files
  (live text, binaries by blob), main/engine/settings, linked collections, bib keys, claims (+evidence, anchors re-found
  by quote); no members, share links, comments, suggestions, builds, git history (`projects/copying.py`)
- `GET /api/projects/{id}/members` · `PUT /api/projects/{id}/members/{user_id}` `{role}` (changes a member's role;
  404 `not_a_member` otherwise) · `DELETE …` (owner)
- Invitations (ADR 3 §11; owner, session only): `GET /api/projects/{id}/invitations` →
  `[{id, user_id, username, display_name, role, invited_by, created_at}]` · `POST …` `{user_id, role}` → 201 one of
  those (409 for members; inviting again replaces the pending one) · `DELETE …/{invitation_id}` (withdraw). Invitee
  (session only): `GET /api/invitations` → `[{id, project: {id, title, owner: {display_name}}, role, invited_by,
  created_at}]` · `POST /api/invitations/{id}/accept` → project with `role` · `POST /api/invitations/{id}/decline` → 204
- `GET /api/projects/{id}/member-candidates?q=` (owner, session only; `q` ≥ 2 chars) → `[{id, username, display_name}]`,
  ≤ 10 enabled users who are neither members nor invited, by prefix of the user name or of a display-name word
- `GET /api/projects/{id}/files` → `[EditorFile]` (see `frontend/src/components/editor/context.ts`)
- `POST /api/projects/{id}/files` `{path, kind: "text"|"folder", content?}` · `POST /api/projects/{id}/files/upload`
  (multipart `file`, `path`; .tex/.bib/.sty/.cls/.txt/.md/… → text, else binary; zip upload unpacks)
- `PATCH /api/projects/{id}/files/{file_id}` `{path}` (rename/move; folders move children) · `DELETE …`
- `GET /api/projects/{id}/files/{file_id}/raw` (text or binary, correct mime)
- `GET /api/projects/{id}/download.zip` (live sources incl. generated files)
- `GET /api/projects/{id}/search?q=&regex=&case=&word=&include=&exclude=` (viewer) → `{files: [{file_id, path, generated, count, matches: [{from, to, line, before, cut_before, match, after}]}], total, listed, file_count, truncated}`; offsets in UTF-16 code units, ≤ 2000 listed matches, `regex` module with a per-file timeout (422 `pattern_too_slow`); include/exclude are comma-separated globs (`projects/search.py`)
- `POST /api/projects/{id}/replace` (editor) `{q, regex, case, word, include, exclude, replacement, files?, expected_counts?, match_from?}` → `{files: [{file_id, path, count}], total, skipped}`; minimal edits per file via `ydocs.service.apply_edits`, generated files skipped, all or nothing, 409 when `expected_counts` no longer hold; publishes `files` `{action: "replaced"}`
- `GET /api/projects/{id}/events` SSE: `event: <type>\ndata: <json>` for `files`, `build`, `comments`,
  `claims`, `suggestions`, `refs`, `git`, `members`; keep-alive comments every 20 s.
- `GET|POST /api/projects/{id}/share-links` (owner/editor; `editor` links owner only) `{role, label,
  expires_days? (1–30, default 30)}` → includes the secret once (`token`, `url`:
  `${PUBLIC_BASE_URL}/s/<token>`); the list adds `created_by_name`, `renewable` · `POST …/{link_id}/renew`
  (owner; the creator of a view or comment link) · `DELETE …/{link_id}`
- `GET /api/share/{token}` (public, token-gated) → `{project_id, title, role}`

C builds:
- `POST /api/projects/{id}/compile` `{}` (editor; viewers may compile too — read-only effect) → Build
- `GET /api/projects/{id}/builds?limit=20` → `[Build]` (without diagnostics) · `GET /api/projects/{id}/builds/{n}` → Build with diagnostics (`n` may be `latest`)
- `GET /api/projects/{id}/builds/{n}/output.pdf` (Range) · `…/output.synctex.gz` · `…/log` (text/plain)
- `GET /api/projects/{id}/wordcount` → `{words, headers, captions, math_inline, math_display, per_file}` (texcount)
- Build shape and Diagnostic shape: `frontend/src/components/editor/context.ts`.

D git:
- Smart HTTP: `/git/<slug>.git/…` with HTTP Basic (user = username, password = agent token with
  scope `git`, or user `share` + share token) and `/git/s/<share token>/<slug>.git/…` (no prompt).
  View links: fetch only. Edit links + members ≥ editor: push (ff-only `main`).
- `GET /api/projects/{id}/git` → `{clone_url, clone_url_share_hint, head, dirty, last_snapshot_at}`
- `GET /api/projects/{id}/history?limit=50&path=` → `[{sha, message, authors:[name], at, files:[{path, status}]}]`
- `GET /api/projects/{id}/history/{sha}/diff?path=` → `{files:[{path, status, diff}]}` (unified)
- `GET /api/projects/{id}/history/{sha}/files/{path:path}` → raw content at commit
- `POST /api/projects/{id}/history/{sha}/restore` `{paths?: [..]}` (editor) → applies as edits, origin `system`
- `GET|POST /api/projects/{id}/versions` `{label}` → snapshot now + tag `v/<n>`; list

F references / comments / claims / suggestions:
- ~~`GET /api/projects/{id}/collections` · `PUT|DELETE /api/projects/{id}/collections/{collection_id}`~~
  *Superseded → [REORG.md](REORG.md) §4: removed; use `/api/projects/{id}/papers`.*
- `GET /api/projects/{id}/bib` → `[{key, paper_id, paper_ref, title, authors, year, venue, source, bib_path, match}]`
- `POST /api/projects/{id}/bib/add` `{paper_id | identifier, key?}` → `{key}` (adds the paper to the project; an unknown id becomes a project paper without PDF). *Superseded → [REORG.md](REORG.md): no `collection_id`, no Wanted inbox.*
- `GET /api/projects/{id}/bib/unresolved` → `[{key, sites:[{path, line}]}]`
- `GET /api/projects/{id}/threads?file_id=&resolved=` → `[{id, anchor, created_by, guest_name, created_at, resolved_at, comments:[{id, author, guest_name, body, created_at, edited_at}]}]`
- `POST /api/projects/{id}/threads` `{file_id, start, end, body}` or `{file_id, rel_start, rel_end, body}` (commenter)
- `POST …/threads/{tid}/comments` `{body}` · `PATCH …/comments/{cid}` · `DELETE …/comments/{cid}` · `POST …/threads/{tid}/resolve|reopen`
- `GET /api/projects/{id}/claims` → `[{id, anchor, kind, cite_keys, status, verdict, note, evidence:[{paper_id, paper_ref, title, item_key, kind, text, locator, file_id}], updated_at}]`
- `POST /api/projects/{id}/claims` `{file_id, start, end, kind?, evidence?: [{paper, item_key}]}` · `PATCH|DELETE …/{claim_id}`
- `POST …/claims/{claim_id}/evidence` `{paper, item_key, note?}` · `DELETE …/claims/{claim_id}/evidence/{paper_id}/{item_key}`
- `POST …/claims/{claim_id}/verify` → claim (LLM judge + mechanical checks; internal, may use confidential papers)
- `POST …/claims/{claim_id}/suggest-evidence` → `[{paper_ref, item_key, text, score, locator}]`
- `GET /api/projects/{id}/claims/scan` → `[{file_id, path, start, end, line, sentence, keys, claim_id|null}]` (all `\cite` sites)
- `GET /api/projects/{id}/claims/context?file_id=&start=&end=` (viewer) → `{file_id, path, kind, cite_keys, source: "selection"|"sentence"|null, sentence, sentence_start, sentence_end, line}` (claim form defaults; `POST …/claims` also takes `cite_keys`)
- Re-attach / confirm an anchor (same id, state `ok`, confidence 1; body like creation: `{file_id, start, end}` and/or `{rel_start, rel_end}`): `PUT …/threads/{tid}/anchor` (commenter), `PUT …/claims/{cid}/anchor` (editor; citation keys follow the new passage, changed text → `unchecked`), `PUT …/suggestions/{sid}/anchor` (editor; pending or stale → pending, `original` = new text). `anchors.reattach` / `reattach_from_client` (B, additive)
- `GET /api/projects/{id}/anchors/{aid}/origin` (viewer) → `{sha, at, path, first_line, passage_line, before, passage, after}`: the git snapshot showing the passage an anchor was first placed on (its `original_quote`; every anchor JSON also carries `original_quote`, `original_path`, `created_at`); 404 `not_in_history` when none holds it (docs/develop/anchors.md)
- `GET /api/projects/{id}/suggestions?status=pending` → `[{id, anchor, original, replacement, rationale, author_kind, chat_id, turn_id, created_by, status, created_at}]` (`rationale` null for agent suggestions when the caller is external: it may quote library text)
- `POST /api/projects/{id}/suggestions` `{file_id, start, end, replacement, rationale?}` (user suggest mode) · `POST …/{sid}/accept|reject`
- Track changes (docs/develop/track-changes.md): `POST …/suggestions` takes `tracked`; `PATCH …/{sid}` `{replacement, file_id?, start?, end?, rel_start?, rel_end?}` and `DELETE …/{sid}` (author only) · `POST …/suggestions/decide-all` `{decision, file_id?, author?}` (editor)
- Project chat: existing `/api/chats` with `project_id` (F extends `POST /api/chats` to accept it). *Superseded → [REORG.md](REORG.md) §4: chats and reports live under `/api/projects/{id}/chats…` and `/api/projects/{id}/reports…`; the global routes are removed.*
- Every change publishes a project event (`comments`, `claims`, `suggestions`, `refs`).

## Frontend contracts

- `frontend/src/components/editor/context.ts` (written by coordinator, owned by E1): `EditorContext`,
  `EDITOR_CTX`, `EditorFile`, `Build`, `Diagnostic`. E1 provides it in `ProjectEditorView`.
- `@/components/editor/latex/index.ts` (E2) exports `latexContributions: EditorContribution` (was
  `cm/index.ts` → `latexExtensions`); E1's editor component applies it to every `.tex/.sty/.cls/.bib` editor.
- `@/components/editor/annotations/index.ts` (G) exports `annotationContributions: EditorContribution[]`
  (superseded `annotationExtensions(ctx, file, ytext): Extension[]` of the CodeMirror editor).
- Panels, no props, `inject(EDITOR_CTX)`: E2 `latex/OutlinePanel.vue`; G `annotations/{CommentsPanel,
  ClaimsPanel,ReviewPanel,ReferencesPanel,ProjectChatPanel}.vue`. E1 places Outline under the file tree
  and the five G panels in the right side panel tabs (plus its own History panel).
- API clients: E1 `lib/writing/api.ts` (A, C, D routes), G `lib/annotations/api.ts` (F routes), B
  `lib/collab/*`. All send `X-Share-Token` when `ctx.shareToken` is set (helper exported by E1 from
  `lib/writing/api.ts`: `writingRequest(path, opts, {shareToken, guestName})` and `shareQuery(auth)` for direct URLs (already in `lib/writing/http.ts`, written by the coordinator; X-Guest-Name is URI-encoded)).
- Design rules from `CLAUDE.md` apply (mpa tokens, rows not cards, reka tooltips, motion roles).
