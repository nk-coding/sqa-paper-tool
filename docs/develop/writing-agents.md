# Writing projects: references, annotations and agents

Backend package `sqa_papers.writing` (stream F of the writing build, see `docs/WRITING.md`; the
project-centred structure of `docs/REORG.md` wins over it). It ties a project's optional LaTeX
manuscript to the project's own papers (its literature, `project_papers`): references come from
the project papers, claims in the text point at evidence items of those papers, and agents read,
propose or edit. Other streams are reached only
through `writing/_ext.py` (lazy imports of `projects`, `ydocs`, `anchors`, `builds`).

## References

- All the project's papers (`project_papers`, added under Literature, by an agent, or through
  `POST /bib/add` which adds the paper to the project) are written into the generated, read-only
  `sqa-refs.bib` (`project_files.generated = 'sqa-refs'`, written as origin `system`). A project
  without a manuscript has no files and no `sqa-refs.bib`; adding a manuscript later fills it.
- **Managed keys never change by themselves.** A paper gets its key once (`project_bib_keys`, source
  `managed`): the key of its imported BibTeX entry (`project_papers.bibtex_key`) if free, else
  `<last><year><word>` with a/b suffixes (`bibtex.make_key`). Metadata changes rewrite the entry
  but not the key; a paper removed from the project leaves the file, its key stays reserved and
  comes back unchanged. The only other change is an explicit one by an editor (next item).
- **A paper's entry is project data** (`writing/paper_bib.py`, guards
  `test_writing_an_edited_paper_entry_lands_in_sqa_refs_bib.py`,
  `test_writing_a_paper_key_changes_only_to_a_free_key.py`,
  `test_writing_paper_bibtex_follows_roles_and_hides_confidential_papers_from_guests.py`).
  `GET|PUT|DELETE /projects/{id}/papers/{paper_id}/bibtex` and the tools `get_paper_bibtex`,
  `set_paper_bibtex`, `reset_paper_bibtex` (one implementation). The entry in `sqa-refs.bib` is
  `project_papers.entry` (`{type, fields, order}`; jsonb loses key order, so `order` keeps the
  typed field order) or, without one, generated from `papers` metadata. Generated values are
  escaped for LaTeX (`bibtex.latex_text`, guard
  `test_generated_bibtex_escapes_latex_special_characters.py`): metadata is plain text, so a title
  "Q&A" must not break pdflatex; `& % $ # _ ~ ^ \` are escaped outside inline math (`& % #` inside
  it too), what already is LaTeX (`\&`, `\'e`, `$O(n^2)$`, any `\command`) stays, `doi` and
  `eprint` stay verbatim (styles pass them to `\url`/`\doi`). A stored entry is BibTeX as its
  author wrote it and is kept as is. Why on `project_papers`:
  the paper row is shared by every project holding it, and one project's BibTeX taste (booktitle
  spelling, protected capitals) must neither leak into nor be overwritten by another's. `PUT` takes
  exactly one entry (`bibtex.parse_one`: values as written minus the outer delimiter, whitespace
  collapsed; `422 invalid_bibtex` with `Line N:` for parser aborts, duplicate or unbalanced fields,
  stray text, `@string`/`@preamble`); an entry equal to the generated one is stored as NULL so it
  keeps following the metadata. `DELETE` sets NULL (this also drops an imported entry). Saving pins
  the key (a placeholder `anonpaper…` an editor kept is no longer re-derived). A new key must be
  free of every `project_bib_keys` row (reserved ones included) and every .bib entry
  (`409 key_taken`); a key some `\cite` uses (`latex.cite_key_spans`, comments masked) needs
  `rename_citations`, else `409 key_cited` naming the files. Renaming is one `ydocs.apply_edits`
  per .tex file with `expect` on every span (a concurrent change → `409 conflict`, the transaction
  rolls back), so open editors update live and anchors survive; `claims.cite_keys` follow by
  `array_replace`. Papers matched to a user .bib entry (source `user`) are read-only here
  (`mode: user`, path and line; saving answers `409 defined_in_user_bib` naming that file and line and
  the two ways out: edit the entry there, or delete it there and set the entry here with the same key). Viewers read, editors write, share-link
  guests never write (as for every paper change); external callers get 404 for confidential papers.
- `POST /bib/add` with `key` assigns exactly that key (the quick-fix for an unresolved
  `\cite`): `409 key_taken` if another paper or any .bib file has it, `409 paper_has_key` if the
  paper is already cited under another key.
- User .bib files are matched to the project's papers by DOI → arXiv id → normalised title + year
  (source `user`, `match` = `doi|arxiv|title|NULL`); a managed key wins over a user entry.
- `GET /bib` regenerates `sqa-refs.bib` when it is out of date (cheap no-op otherwise), so papers
  added to the project appear without hooks in the literature code.
- **Confidential papers** stay in the managed bib (members must compile), but external callers —
  agent tokens and share-link guests, signed in or not (`Who.is_external`) — never see them: `read_project_file`,
  the raw route, the project search and ZIP downloads give `sqa-refs.bib` without their entries
  (`refs.external_bib`, a header comment counts the omitted ones), guests and tokens never join
  its live room (close code 4403), `GET /bib`, the project's paper list and `GET /claims` omit
  them, and adding such a paper to the references or as evidence answers 404. Claims reach them
  with addresses and locators only: no item text, no verdict. The uncapped internal `verify` /
  `suggest-evidence` routes refuse them. Git clones leave the platform too, so every snapshot is
  the external view (`refs.external_files`; the sidecar without confidential evidence), and a
  pushed sidecar never removes evidence it could not contain.
  *Since 2026-12-11 (docs/PLAN.md §10)* agent tokens see confidential papers in the paper list,
  the literature tools and their BibTeX entries (`Who.hides_confidential` is true for guests only;
  how much text they get is `access.visibility.whole_paper_allowed`), and never flip the flag. The
  files above (`sqa-refs.bib` read as a file, ZIP, git) keep the external view for tokens too; the
  compiled PDF and log may cite confidential papers, deliberately. Claims (`claims.views(who)`):
  tokens link, cite, see and remove evidence of confidential papers; its item text stays withheld
  (address and locator; the text only through the capped paper tools), evidence of open papers comes
  with text, and evidence notes stay internal for every paper. Guests keep the view described above
  ([claim verification](./claim-verification#visibility)).
  *Since 2026-12-20 (docs/PLAN.md §10)* the external `sqa-refs.bib` of tokens, git and downloads keeps
  the entry of a confidential paper whose public identifier is confirmed (`papers.doi`/`arxiv_id`,
  `project_papers.has_public_identifier`; identifiers suggested from inside a PDF do not count):
  published metadata, and a deployed agent's local build showed `[?]` for it. `refs.left_out` decides
  (`external_bib(guest=…)`, header reason `WHY_UNCONFIRMED`); `GET /bib` for tokens lists those keys.
  Share-link guests' raw route, ZIP and search still leave out every confidential paper
  (`WHY_GUEST`); a share link's git clone is the one tree, so it carries the confirmed entries too
  (guard `test_a_confidential_paper_with_a_public_identifier_keeps_its_entry_in_exported_bibs.py`).

## Anchors, comments, claims, suggestions

Every annotation hangs on an anchor of stream B (sticky Yjs positions + TextQuote fallback).
Routes accept offsets (`start`, `end`) or the browser's `rel_start`/`rel_end` (base64 Yjs
RelativePositions); when the server cannot place the latter yet (the client update is not
persisted), the offsets are used, without offsets the answer is `409 positions_unknown`.

- **Claims**: `citation` claims sit on a sentence with `\cite` (`cite_keys` from the anchored text),
  `free` claims anywhere. Evidence must name an existing item of an analysed paper and stores the
  paper's current file (`claim_evidence.file_id`) so the citation carries its PDF version.
  `GET /claims/scan` lists every cite site (natbib, biblatex, starred, multicite; comments skipped)
  with its sentence and the covering claim. `verify` runs `access.verify` per cited/attached paper
  (internal principal: confidential allowed, not budget-counted); status = best per-paper verdict
  (supported > partial > contradicted > unsupported), downgraded to `partial` when a number of the
  claim is missing from the attached evidence. `suggest-evidence` uses the hybrid search over the
  cited papers (free claims: all the project's papers).
- **Citing an item** (drag & drop in the editor, `cite_item` for agents): key via `refs.add`, then
  `\cite{key}` (or a quotation + cite) at the place, appended to a `\cite` right before it, then the
  claim that covered the place gets the item as evidence, else a new `citation` claim on the sentence
  around the cite. The text rules exist twice on purpose: `writing/citing.py` (server, one call for
  agents) and `components/editor/latex/citeDrop.ts` (the browser applies the edit itself so it is
  one local undo step through the Yjs binding, which a server write would not be). Their guards
  (`test_writing_an_agent_cites_an_item_and_links_its_claim_in_one_call.py`,
  `droppedEvidenceBecomesACiteOrAQuotation.test.ts`) check the same cases; change both together.
  The browser creates the claim only once `GET /claims/context` returns the same sentence it sees
  (the server has the edit), so the anchor never falls back to stale offsets. The drag payload
  (`application/x-sqa-evidence+json`) carries one item's address and its text (capped), never more.
- **Suggestions** store the text they replace (`original`). Accept (editor) applies through
  `ydocs.service.apply_edits(expect={start: original})`; if the anchor is orphaned or the text there
  changed, the suggestion becomes `stale` and accept answers `409 stale`. Empty ranges are
  insertions. `turn_id` names the project-chat turn that proposed it (for "accept all from this turn").
  External callers (tokens, share-link guests) get an agent's suggestion without its rationale, and
  without its `replacement` and evidence sentences (`replacement_withheld: true`, evidence addresses
  only) until a member accepted it ([ADR 3](decisions/0003-untrusted-editors) §12): the chat agent
  reads confidential papers whole, so a prompt injection could make it write their text into a
  suggestion. A token still reads back what its own user's tokens proposed (no `chat_id`); it wrote
  that text itself (`suggestions._withheld`, guard
  `test_agent_replacements_reach_external_callers_only_after_a_member_accepts.py`).
- **Sidecar** `.sqa/claims.json` (`writing.sidecar`, called by the git bridge): stable JSON of all
  claims (anchor quote/prefix/suffix/path/pos_hint, kind, cite keys, status, evidence addresses).
  Import upserts by id and re-anchors by quote; claims missing from the file are kept, only ids
  under `deleted` are removed; `status` is never taken from the file.

Roles: reading needs `viewer`; comments, claims, evidence, verification and suggest mode need
`commenter`; accepting/rejecting suggestions, adding or removing project papers and adding references
need `editor`. Every change publishes a project event (`comments`, `claims`, `suggestions`, `refs`).

## Project chat (in-platform agent)

Every chat belongs to a project: `POST /api/projects/{id}/chats` (member ≥ viewer) creates one
whose scope is the project's papers (confidential ones included: the chat is internal);
`GET /api/projects/{id}/chats` lists them (private to their owner unless shared with the project's
members). There is no global chat. When the project has a manuscript, the agent gets besides the
paper tools (`chat/project_tools.py`):

| Tool | Role | Does |
|---|---|---|
| `list_project_files` | viewer | file tree (generated files marked read-only) |
| `read_project_file` | viewer | numbered lines `start_line..end_line`, ≤ 400 lines / 40k chars |
| `search_project` | viewer | grep (case-insensitive regex, literal fallback; the search panel's engine and time limits, 422 `pattern_too_slow`) → `path:line: text` |
| `get_diagnostics` / `compile` | viewer | latest build / build now, with diagnostics |
| `list_claims` | viewer | claims with status, cite keys, evidence addresses |
| `attach_evidence` | commenter | evidence item to a claim (by id, or `path` + unique `quote`; creates the claim) |
| `propose_edit` | commenter | unique exact `find` → `replace` as a **suggestion**, never a direct write; `evidence` `[{sentence, address}]` is linked as claims on accept ([claim verification](./claim-verification)) |

There is deliberately no writing tool (guard `test_writing_the_project_agent_cannot_write_directly.py`).
Membership is re-checked on every call.

**Limits** ([ADR 3](decisions/0003-untrusted-editors) §12, `chat/limits.py`): a turn's `model` must be
`LLM_MODEL` or one of `LLM_CHAT_MODELS` (else 422 `model_not_allowed`); per user at most
`CHAT_TURNS_PER_HOUR` (60) turns started per hour and `CHAT_CONCURRENT_TURNS` (2) running at once
(429 `chat_turn_limit`, before the stream starts). Both are counted in `usage_events`
(`sqa_papers/hourly_limits.py`, the same counter as the guest quotas: check and count under an
advisory lock, shared by every backend process); a running turn's slot is freed when its stream ends and expires after 15 minutes otherwise.
Guard: `test_chat_turns_are_limited_per_user_and_name_only_allowed_models.py`.

**SSE**: besides the chat events (`chat/engine.py`), a chat of a project with a manuscript emits
`{"type": "suggestion", "id", "path", "status": "pending", "turn_id"}` when `propose_edit` created a
suggestion, so the review margin can refresh. It is live-only (not stored in the turn's steps; the
`propose_edit` tool step is) and unknown to the chat reducer, which ignores it. The
project event stream sends `suggestions` as well.

## External agents

Agent tokens are created in a project and work only there (`api_tokens.project_id`); the project
tools (`access/tools.py`, scopes `projects:read` / `projects:write`) take no project argument and
are listed in [Connecting agents](../agents/mcp.md). They edit directly (origin `token`), need the
token user's membership (editor for writes) and are audited with `audit_log.project_id`.
