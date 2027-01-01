# Agent parity

The whole writing process of a paper must be doable by an **external agent** holding a project
token — typically Claude Code in a VM next to the code the paper is about — not only by people in
the browser and the internal project chat. Rule (CLAUDE.md, Invariants):

> Every writing capability a project member has in the UI is also available to project-token agents
> (MCP + REST from `access/tools.py`), unless this page lists it as deliberately excluded with a
> reason. A new UI capability ships with its tool, its matrix row and its guard in the same commit.

## How it is enforced

- **One source.** `backend/src/sqa_papers/access/agent_parity.py` (`ROWS`) lists every capability
  with its status, the tools and the project routes behind it, and the reason. The table below is
  generated from it (`cd backend && uv run python -m sqa_papers.access.agent_parity` rewrites both
  language versions).
- **Guard** `test_every_writing_route_is_reachable_by_agents_or_listed_as_excluded.py` walks
  `api_routes(app)` and fails when a route below `/api/projects/{project_id}` is in no row, a row
  names a route or tool that does not exist, a registered tool has no row, a "REST only" row's route
  is closed to tokens, an excluded row's route is open to tokens without a named guard test proving
  the refusal, or this page differs from the generated table.
- **Guard** `test_every_agent_tool_is_documented_in_the_agent_guide.py`: every tool of the registry
  appears with its scope in [MCP and REST](../agents/mcp).
- **Proof** `test_a_claude_code_agent_writes_a_paper_with_only_a_project_token.py`: with nothing but
  a token, an agent writes `main.tex` and a section, uploads a figure, adds a paper by arXiv id and
  uploads its PDF, finds evidence within the caps, cites it (`\cite` + claim with evidence),
  compiles, reads diagnostics, the PDF and SyncTeX, adds a second root document, compiles it as
  target and makes it the main file, answers and resolves a comment, cannot clobber a concurrent
  edit, downloads the zip — and clones, pushes and sees the push in the live text with the same
  token.
- **Exclusions with open routes** are proven by `test_tokens_are_refused_what_agent_parity_excludes.py`
  (and the verification guard for "only humans verify").

Operator tools outside a project (admin routes under `/api/admin`, `sqa-papers` commands such as
`reanalyse`) are not project capabilities and have no rows: a project member cannot use them either
([Ingest → Re-analysing a file](./ingest#re-analysing-a-file) says why re-analysis is one).

How the gate is read: `projects.access.project_viewer(…, tokens_ok=…)` marks its dependency with
`__tokens_ok__`; agent gates (`agent_principal`, `require_scope`) are token gates by definition.

## Adding a capability

1. Build the UI and its route as usual.
2. Add the tool (`access/tools.py` or a module of `access/project_tools/`), with the scope that
   matches the role (`projects:read` viewer-level, `projects:write` changes, `register` literature).
3. Add or extend the row in `agent_parity.py`; regenerate this page; document the tool in
   `docs/agents/mcp.md` (EN + DE).
4. If agents must not do it: status `no`, a reason, and either keep the route closed to tokens
   (`tokens_ok=False`) or refuse inside the handler and name the guard test in `guard`.

## Decisions

- **Scopes.** Reading the project: `projects:read`. Every change to text, files, comments,
  suggestions, history and settings: `projects:write`, with the token user's current role (editor for
  writing, commenter for comments). Managing the literature (add, upload PDF, import BibTeX, note,
  remove): `register` plus the editor role. Paper content: `read`, always capped and budgeted.
- **Direct edits, safely.** Tools write into the same live Yjs document as the editors (minimal diff
  or exact find/replace), so people see agent edits live and comments and claims stay anchored.
  `read_project_file` returns the file's `sha256`; `write_project_file`/`edit_project_file` take it
  as `expected_sha256` and answer `conflict` instead of overwriting a concurrent human edit.
  `propose_edit` is there for changes a person should approve.
- **Binary uploads.** `upload_project_file` / `upload_paper_pdf` take base64 (≤ 25 MB); larger files
  go through the multipart routes with the same token. Both count against one allowance of 120
  uploads per user and hour (all tokens), from `audit_log`.
- **Whole open papers, capped confidential ones** (ADR 10). A paper
  the project holds non-confidentially can be read whole (`get_paper_text`, `get_paper_pdf`,
  uncapped excerpts); a confidential one only as capped, budgeted excerpts and single figures/tables.
  The member reader routes stay closed to tokens; only members flip the flag. Everything else about a
  confidential paper (metadata, BibTeX entry, claims citing it) is visible to tokens and share-link
  guests ([ADR 10](decisions/0010-confidential-protects-the-pdf)).
- **SyncTeX on the server.** Agents cannot click into a PDF: `find_pdf_for_source` and
  `find_source_for_pdf` answer both directions from the build's `output.synctex.gz` (a port of the
  browser's parser).
- **Owner things stay with people**: members and invitations, share links, tokens and their call
  log, archiving (by hand or automatically), deleting and copying the project. Accepting or declining an invitation
  (`/api/invitations`, outside any project) is the invitee's own decision and session-only. The internal chat and its reports are not for tokens (uncapped,
  confidential text); an external agent is its own agent.
- **A person's own list stays theirs.** Personal project tags (`/api/me/tags`,
  `/api/me/projects/{id}/tags`) organise one user's project list; they are outside
  `/api/projects/{project_id}`, session-only (`current_user`), and no project capability, so the
  matrix has no row for them ([Data model](./data-model#personal-project-tags)).
- **Diagrams render in the browser.** A HyLiMo diagram (`.hyl`) is text and fully agent-editable;
  only writing its PDF is excluded (`files.diagram_pdf`): HyLiMo is JavaScript and the backend has no
  JavaScript runtime. A member's browser re-renders stale PDFs on its own, or the agent renders with
  `@hylimo/cli` and uploads ([HyLiMo diagrams](./hylimo#agents)).
- **Git or tools.** Bulk file work (many files, binaries, refactorings) is easiest through git with a
  `git`-scoped token: a push is merged three-way into the live documents. Literature, claims,
  comments, compiling and SyncTeX are tools.

## Open points

- Rows marked *in progress* are being built by another stream and become `tool` or `no` when it lands.

## Matrix

<!-- parity:begin (generated from access/agent_parity.py) -->
| Area | Capability (UI) | Agent | Scope | Tools | Why |
|---|---|---|---|---|---|
| Project | Read the guide for agents (Agent tokens → Connect an agent) | tool | any | `get_agent_guide` | Static text, no paper data: any token may read it (also the MCP resource sqa://agent-guide and GET /api/v1/agent/guide). |
| Project | Open the project (title, role, manuscript, git URL) | tool | projects:read | `get_project` | Starting point of every session. |
| Project | Project settings: title, description, spell language, track changes for everyone | tool | projects:write | `update_project_settings` | Editor-level settings of the text. |
| Project | Add a manuscript (template) to a literature-only project | REST only | projects:write | – | One-time setup a person does when creating the project; PATCH {manuscript: true, template} with projects:write works for agents that need it. |
| Project | Archive or delete the project; archive it automatically after days without activity (owner) | excluded | – | – | The project's lifecycle is its people's decision; a token must not remove the project it works in nor set it to archive itself (PATCH archived / auto_archive_days are refused to tokens). |
| Project | Choose the review rule (four-eyes) in project settings | excluded | – | – | The owner decides how independent verification and sign-off must be; a token must not loosen it. |
| Project | Choose your own watch level in project settings → Notifications (all, participating, mentions, off) | excluded | – | – | A token has no inbox; the setting belongs to the person (ADR 6 §9). Tokens and share links are refused at the gate. |
| Project | Copy the project (owners) | excluded | – | – | Creates a project outside the token's one project; people copy only projects they own (ADR 3 §7). |
| Project | Export the whole project to one file (owners) | excluded | – | – | The archive carries confidential papers and sources whole; only owners export, in person, and every export is audited (ADR 8 §4). |
| Project | Import a project archive or LaTeX ZIP as a project (project list) | excluded | – | – | Creates a project outside the token's one project, like a copy (ADR 8 decision 6); the routes are session-only and outside /api/projects/{project_id}. |
| Project | Recent confidentiality changes (owners) | excluded | – | – | The owner's oversight of who flipped the confidential flag; tokens cannot flip it. |
| Project | See the members | REST only | projects:read | – | Names and roles only; GET members with the token is enough. |
| Project | Add, change or remove members | excluded | – | – | Who may see the project stays with its owner; a token cannot widen access. |
| Project | Invite people; see and withdraw pending invitations | excluded | – | – | Inviting widens access like adding a member did, so it stays with the owner. Accepting or declining is a person's own decision (session-only /api/invitations, outside any project). |
| Project | Share links for guests | excluded | – | – | A token must not hand out access to people outside the project. |
| Project | Agent tokens and their call log | excluded | – | – | No self-escalation; the call log is the people's oversight of agents. |
| Project | See and reset agents' lifetime excerpt budgets (owner) | excluded | – | – | The budget limits what tokens read of confidential papers; a token resetting it would undo it. |
| Project | Live updates of the project (event stream) | REST only | projects:read | – | Server-sent events; MCP has no streams, agents re-read instead. |
| Files | File tree | tool | projects:read | `list_project_files` | Orientation. |
| Files | Open a file | tool | projects:read | `read_project_file` | Text by lines with its version (sha256); binary files via the raw route. |
| Files | Type in the editor | tool | projects:write | `write_project_file`, `edit_project_file`, `edit_project_files` | Writes merge into the live document (minimal diff or exact find/replace); expected_sha256 refuses to overwrite a concurrent edit. |
| Files | Live collaboration, cursors and presence | REST only | projects:read | – | Tool writes reach every open editor live; the raw Yjs websocket is for browsers. |
| Files | New file, new folder, new HyLiMo or draw.io diagram | tool | projects:write | `write_project_file`, `create_project_folder` | write_project_file creates missing files (a diagram is a .hyl or .drawio text file). |
| Files | Upload files, images, zips | tool | projects:write | `upload_project_file` | Base64 through the tool (≤ 25 MB) or multipart REST; rate-limited per user. |
| Files | Rename or move | tool | projects:write | `move_project_file` | Structure work. |
| Files | Delete files and folders | tool | projects:write | `delete_project_file` | History keeps every snapshot. |
| Files | Search the project | tool | projects:read | `search_project` | Same rules as the search panel. |
| Files | Replace across the project | tool | projects:write | `replace_in_project` | All files or none; expected_total guards against changes since the search. |
| Files | Outline | tool | projects:read | `project_outline` | Computed in the browser; the tool does the same on the server. |
| Files | Download the sources as zip | REST only | projects:read | – | Binary bulk download; agents use git clone for the same files. |
| Files | Clone, pull and push the project with git | git | git | – | Bulk file work: clone with the token (scope git), push merges into the live text. |
| Files | Spell check, add a word to the dictionary | tool | projects:write | `add_spelling_words`, `update_project_settings` | The check takes words (POST spellcheck); the dictionary and language are tools. |
| Files | Write a diagram's PDF, HyLiMo or draw.io (export button, automatic export) | excluded | – | – | HyLiMo and draw.io render in JavaScript, in the browser (draw.io's editor needs a browser window); the backend image deliberately has no JavaScript runtime. Agents write the .hyl or .drawio source (its `// export:` line or `<!-- export: -->` comment names the PDF) with the file tools; a member's browser with the project open re-renders a PDF older than its source by itself, or the agent renders with @hylimo/cli or draw.io desktop (`drawio -x -f pdf --crop`) and uploads the PDF (upload_project_file). |
| Literature | Literature list with state, keys, notes | tool | read | `list_project_papers`, `find_paper`, `paper_status` | `confidential` marks papers tokens get only as capped excerpts. |
| Literature | Add by DOI, arXiv id or title | tool | register | `register_paper` | The project's own row from the public metadata lookup (ADR 3 §2); only identifiers leave the house. Starts confidential unless the agent uploads its PDF itself ([Ingest](./ingest#the-confidential-flag-at-the-start)). |
| Literature | Upload a paper's PDF | tool | register | `upload_paper_pdf` | Rate-limited per user; a PDF starts confidential unless the project entered its DOI/arXiv id. |
| Literature | Import BibTeX | tool | register | `import_bibtex` | Ambiguous entries are skipped (a person resolves them in the dialog). Newly held papers start confidential, as with `register_paper`. |
| Literature | Move a .bib file's papers to Literature | tool | projects:write | `move_bib_to_literature` | Adding sqa-refs to the document needs add_to_bibliography, as the dialog asks a person. |
| Literature | Add a cited work from its reference card and find the passages that back the citing sentence | tool | projects:read, projects:write | `find_cited_quotes`, `get_cited_quotes` | Adds the work by DOI, arXiv id or title when the project lacks it; passages come back as addresses (text through get_passage, so a confidential work only as capped excerpts); waits for a missing PDF. |
| Literature | Note on a paper | tool | register | `set_paper_note` | Project text, not paper text. |
| Literature | Mark a paper confidential | excluded | – | – | Decides whether agents get the PDF and full text, so only members set it. |
| Literature | Remove a paper | tool | register | `remove_project_paper` | Its key stays reserved. |
| Literature | Edit a paper's BibTeX entry | tool | projects:read, projects:write | `get_paper_bibtex`, `set_paper_bibtex` | Same rules as the dialog (free keys, cited keys only with renaming). |
| Literature | Read a paper in the reader (outline, figures, tables, passages) | tool | read | `get_paper_text`, `paper_overview`, `list_figures`, `list_tables`, `list_equations`, `list_references`, `get_figure`, `get_table`, `get_reference`, `get_passage`, `search_paper`, `find_statement` | Open papers whole (full text in reading order); confidential ones only in capped, budgeted excerpts. The reader routes are for members; a reference's project paper is in list_references / get_reference. |
| Literature | Open a paper's PDF | tool | read | `get_paper_pdf` | Non-confidential papers only (decision 2026-12-11); a confidential paper never leaves whole. |
| Literature | Search the literature / find evidence for a sentence | tool | read | `search_papers` | Hybrid search over the project's papers; excerpts of confidential ones are capped and budgeted. |
| Literature | Check a statement against one paper | tool | verify | `verify_claim`, `verify_status` | LLM verdict with evidence quotes (capped); not the human verification of a claim. |
| Literature | Ask a question about a paper | tool | read | `ask_paper`, `ask_status` | The server's model answers from the whole paper, confidential ones too, without excerpt budget; only requests for a confidential paper's text itself are refused (ADR 10, amendment). |
| Sources | Sources list, versions, citing evidence | tool | projects:read | `list_sources`, `get_source` | Orientation; confidential ones flagged. The browser routes are closed to tokens (the tools cap). |
| Sources | Open a source in its viewer (a version, a selection) | tool | projects:read | `read_source` | By selector; open sources whole (raw bytes as base64 too, images as the cited region in PNG), confidential ones as capped, budgeted excerpts, never raw, and images never as pixels. |
| Sources | Find text in the sources (the project chat's search_sources) | tool | projects:read | `search_sources` | Lines, table rows, JSON values, web sentences, HTML element text and vision descriptions, each with its citable address; confidential sources only as capped, budgeted snippets, confidential images never. |
| Sources | Upload code, data or images (a new source or a new version) | tool | projects:write | `upload_source` | Base64 through the tool (≤ 25 MB; larger tables through the project tree); rate-limited like other uploads. |
| Sources | Cite a project file as a source | tool | projects:write | `add_source` | Also implicit through file:<path>#… addresses. |
| Sources | Write notes | tool | projects:write | `write_source_note` | Project text; the checker never judges notes. |
| Sources | Set a table's row key (rows follow new versions by it) | tool | projects:write | `set_source_row_key` | Changes how evidence follows, not what anyone may see. |
| Sources | Remove a source | tool | projects:write | `remove_source` | Key stays reserved; citing evidence becomes lost (claims changed). |
| Sources | Mark a source confidential | excluded | – | – | Decides whether agents and guests get the content, so only members set it (like papers). |
| Sources | Add a web link, refetch it | tool | projects:write | `add_source`, `refetch_source` | Only the URL leaves the house; fetched by the worker under the SSRF rules; counts against the upload allowance. |
| Sources | Publish an HTML artefact (people upload a .html file) | tool | projects:write | `publish_artefact` | Self-contained page, shown sandboxed without network; external references are listed as blocked. |
| References | Keys (Literature rows, BibTeX entry) and the managed sqa-refs.bib | tool | projects:read, read | `list_project_papers`, `read_project_file` | Keys come with the literature list; the file reads like any other, every paper's entry included (ADR 10). |
| References | Unresolved \cite keys (Problems panel warnings) and their quick fix | tool | projects:read, projects:write | `list_unresolved_citations`, `assign_citation_key` | List the sites, then give a paper exactly that key. |
| Claims | Cite an item in the text: \cite + claim with evidence | tool | projects:write | `cite_item` | One call: key, cite and claim. |
| Claims | Claims area: the claims, filtered by review state, checker status and file; citations without claim | tool | projects:read | `list_project_claims` | Open papers' items with text; confidential ones with text charged to the excerpt budget (address and locator once it is spent). |
| Claims | Create, edit, delete and re-attach claims | tool | projects:write | `link_evidence`, `update_claim`, `delete_claim`, `reattach_claim` | link_evidence creates the claim on a sentence. |
| Claims | Attach, replace or remove evidence | tool | projects:write | `link_evidence`, `add_claim_evidence`, `replace_claim_evidence`, `remove_claim_evidence` | Any item of a project paper or span of a project source (src:/file: addresses), confidential ones included (for share-link guests with an editor link too). |
| Claims | Check links (verdicts), verify queue, review states | tool | projects:read, projects:write | `request_claim_check`, `list_claim_reviews` | Agents request checks and read verdicts and the people's review states. |
| Claims | Mark a passage as needing evidence (selection menu, optional note); remove a mark (Claims area, key D) | tool | projects:write | `mark_needs_evidence`, `remove_needs_evidence` | Nothing is marked automatically; members and agents set marks and remove them alike. |
| Claims | Take or dismiss the evidence the checker proposes for a partly claim (claim card) | tool | projects:write | `add_claim_evidence`, `dismiss_checker_proposal` | Taking it is adding evidence; a dismissed item is never proposed or attached again for the claim. |
| Claims | Take or dismiss the passages a cited work's search proposes for a claim (evidence list, claim card) | tool | projects:write | `add_claim_evidence`, `dismiss_evidence_proposal` | Taking one is adding evidence; a dismissed passage is not proposed again. |
| Claims | Verify a claim (verified / rejected with a note) | excluded | – | – | Only humans verify: agents never set a review state (no tool; the route refuses tokens). |
| Validation | Validation groups, their progress and sign-off log | tool | projects:read | `list_validation_groups` | Counts as in the Claims area; the sign-off status (none, signed, changed) is derived for every reader. |
| Validation | Create, rename, describe, reorder and delete groups | tool | projects:write | `create_validation_group`, `update_validation_group`, `delete_validation_group` | Agents organise; people verify. |
| Validation | Assign claims to a group (Claims area key G, margin card) | tool | projects:write | `assign_claims_to_group` | Many claim ids at once; null ungroups. |
| Validation | Sign off a group or revoke the sign-off | excluded | – | – | Only people verify and sign off (editor role, every member verified; same guard family as claims.verify): no tool, and the routes refuse tokens. |
| Validation | Export a validation report (md, LaTeX, HTML, zip) | tool | projects:read | `export_validation_report` | Confidential evidence is listed without its excerpt whoever exports; share-link guests get no export. |
| Review | Read comment threads | tool | projects:read | `list_comments` | Review panel. |
| Review | See what a comment or claim was first written about | tool | projects:read | `get_annotation_origin` | Original words on every anchor; the passage in the git snapshot of that moment. |
| Review | Comment on a passage, reply | tool | projects:write | `add_comment`, `reply_comment` | Passages by path + unique quote. |
| Review | Edit or delete own comments | tool | projects:write | `update_comment` | Own comments only. |
| Review | Resolve or reopen a thread | tool | projects:write | `resolve_comment` | Closing the loop on review. |
| Review | Re-attach a lost comment | tool | projects:write | `reattach_comment` | Orphaned or fuzzy anchors. |
| Review | Read suggestions | tool | projects:read | `list_suggestions` | Agent rationales stay hidden from tokens (may quote papers). |
| Review | Suggest a change; type with track changes on | tool | projects:write | `propose_edit` | For changes a person should approve; a tracked change is a suggestion the editor keeps revising. |
| Review | Revise or withdraw own pending changes (typing on, Backspace) | tool | projects:write | `revise_suggestion`, `withdraw_suggestion` | Own suggestions only, like the editor does while its author types. |
| Review | Accept or reject suggestions and tracked changes | tool | projects:write | `review_suggestion` | Editor role, like in the margin. |
| Review | Accept all / reject all (per file or author) | tool | projects:write | `review_all_suggestions` | Editor role, like the margin's review menu. |
| Review | Re-attach a stale suggestion | tool | projects:write | `reattach_suggestion` | The new passage is what it will replace. |
| Compile | Compile (main file or another root document) | tool | projects:read | `compile_project` | Waits or returns at once; viewers are rate-limited like in the UI. |
| Compile | Compile targets | tool | projects:read | `list_compile_targets` | Root documents. |
| Compile | Build status and problems | tool | projects:read | `get_project_build`, `get_project_diagnostics` | Diagnostics point at project files and lines. |
| Compile | How the compiled PDF cites each paper | tool | projects:read | `list_project_claims` | `cited_as` on every paper evidence. |
| Compile | Raw log | tool | projects:read | `get_project_build_log` | Paged. |
| Compile | Compiled PDF (view, download) | tool | projects:read | `get_project_pdf` | The project's own output, not literature. |
| Compile | Preview the PDF with every pending suggestion applied | excluded | – | – | It prints suggestions no member has accepted yet; an agent's unaccepted text is withheld from tokens and guests because it may quote confidential papers (ADR 3 §12). Agents read their own proposals with list_suggestions. |
| Compile | SyncTeX and exact positions: source line ↔ PDF position | tool | projects:read | `find_pdf_for_source`, `find_source_for_pdf` | Agents cannot click; the tools answer both directions (with the position build's exact point). |
| Compile | Switch the main file | tool | projects:write | `set_project_main_file` | Editor role. |
| Compile | Engine and auto-compile | tool | projects:write | `update_project_settings` | Project settings → Manuscript. |
| Compile | Word count | tool | projects:read | `get_project_word_count` | texcount. |
| History | Git clone URL and state | tool | projects:read | `get_project` | get_project carries the clone URL. |
| History | Snapshot now | REST only | projects:write | – | Happens automatically before every clone, fetch and version. |
| History | History, diffs, file at a commit | tool | projects:read | `list_history`, `get_history_diff`, `read_file_at_version` | Snapshots are the external view (no confidential references). |
| History | Restore files or the project | tool | projects:write | `restore_version` | The restore is itself a commit. |
| History | Named versions | tool | projects:read, projects:write | `list_versions`, `create_version` | Git tags v/1, v/2, … |
| Internal agent | Project chat | excluded | – | – | The internal agent reads confidential papers and uncapped text; an external agent is its own agent and asks about a paper with ask_paper. |
| Internal agent | Reports | excluded | – | – | Written from chats with uncapped paper text. |

105 → tool: 78, REST only: 6, git: 1, excluded: 20, in progress: 0
<!-- parity:end -->
