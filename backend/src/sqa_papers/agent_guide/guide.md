# Guide for agents (MCP and REST)

The SQA Paper Tool analyses papers once into citable items (sections, sentences, figures, tables,
equations, references) and hosts a project's LaTeX manuscript, its literature and the claims that
link sentences to evidence. External agents work in it through **MCP** (Streamable HTTP, stateless)
at `<base>/mcp` or through the **REST mirror** at `<base>/api/v1/agent/*`, with a **project token**.
Both serve the same tools with the same rules; they are generated from one registry. `<base>` is the
address the app is served at, path prefix included.

## Finding this guide

- **MCP**: the server's instructions (sent when the client connects) summarise this guide and point
  here. The full text: the tool `get_agent_guide` (every token may call it) or the resource
  `sqa://agent-guide`.
- **REST**: `GET <base>/api/v1/agent/guide` with `Authorization: Bearer <token>` returns this guide as
  Markdown (`text/plain`). `GET <base>/api/v1/agent/tools` and `GET <base>/api/v1/agent/ping` name its
  address in `guide`.
- **People** find it in the app under **Project settings → Agent tokens → Connect an agent**, where
  the snippets for each client are as well. **Copy setup for agent** there copies one text with
  everything needed to connect (addresses, project, token, scopes, config snippets, git clone).

## Connecting

- MCP: URL `<base>/mcp`, header `Authorization: Bearer <token>`. Any client with Streamable HTTP and
  custom headers works; a client that starts only local (stdio) servers can use the `mcp-remote`
  bridge. Keep the token in an environment variable (`SQA_PAPERS_TOKEN`), not in a config file.
- REST: every tool is `POST <base>/api/v1/agent/tools/<name>` with its arguments as a JSON object
  (`{}` for none); see [REST mirror](#rest-mirror).

## Token

A token belongs to **one project**: it is created inside the project under **Project settings →
Agent tokens** (role editor or owner); the secret (`sqa_pat_…`) is shown once. The token acts as its
user, **only in that project**: it sees that project's papers (those marked confidential only as
capped excerpts), its files and claims, and nothing else — no tool takes a project argument. It
stops working when the user leaves the project or the token is revoked. Tokens from before projects
owned everything (no project) were revoked and are rejected. Scopes (the app's labels in brackets):

| Scope | Allows |
|---|---|
| `read` (Read papers) | finding the project's papers, structure, figures, tables, references, search, passages; open papers whole (`get_paper_text`, `get_paper_pdf`) |
| `register` (Manage literature) | manage the project's literature (editor role): `register_paper` (without PDF it shows as missing in Literature), `upload_paper_pdf`, `import_bibtex`, `set_paper_note`, `remove_project_paper` |
| `verify` (Check claims) | `verify_claim`, `verify_status`: the checker's verdict; only people mark claims verified |
| `projects:read` (Read project) | the project: info, read files, compile, diagnostics, claims, papers' BibTeX entries; search, outline, comments, suggestions, history, SyncTeX. Read-only: the token acts as a viewer even if its user may edit |
| `projects:write` (Edit project) | changes to the project **with the user's own role in it** (a viewer's token still cannot edit, a commenter's only comment): edit project files directly (`write_project_file`, `edit_project_file`), link claim evidence, cite paper items (`cite_item`), edit papers' BibTeX entries and keys (`set_paper_bibtex`), move a .bib's papers to the literature (`move_bib_to_literature`); folders, uploads, move and delete, replace across files, comments, suggestions and tracked changes (propose, revise, withdraw, accept, reject, all at once), restore, versions, settings (incl. `track_changes` for everyone). It includes `projects:read` (the read tools accept it too). Never: members, share links, tokens, archiving or deleting the project |
| `git` (Git clone and push) | clone/push the project's repository over HTTP (user name + token as password); push needs the editor role |

The app offers presets: **Read only** (`read`, `verify`, `projects:read`), **Read and edit** (all but
`git`) and **All permissions** (every scope). Creating a token over the API, `"scopes": ["all"]` is
short for every scope (stored expanded).

`get_agent_guide` needs no particular scope (`any`). A tool whose scope the token lacks answers
`forbidden` (HTTP 403); `GET <base>/api/v1/agent/tools` marks each tool `allowed` for the token.
Every call is logged with the project and visible to the token's user in its call log (project
settings); refusals too. A call that cannot be logged returns nothing: `audit_failed` (HTTP 500),
try again.

## Rules agents must expect

- **Non-confidential papers whole, confidential ones in excerpts.** A paper the project holds
  non-confidentially (e.g. a public arXiv paper) can be read whole: `get_paper_text` (every item in
  reading order, paginated) and `get_paper_pdf`, and the excerpt tools are not capped for it. A paper
  marked **confidential** in the project (`confidential: true` in `list_project_papers`; uploaded PDFs
  without a DOI/arXiv id start that way, and so do papers you add without uploading their PDF yourself,
  see "The project's literature") is reachable only as excerpts: text answers carry at most
  `EXTERNAL_MAX_SENTENCES` sentences and `EXTERNAL_MAX_CHARS` characters (`truncated: true` when cut)
  and count against a per-user (all their tokens), per-paper 24 h budget
  (`EXTERNAL_BUDGET_CHARS_PER_PAPER`) and, over all time, at most a quarter of the paper's text (the
  project owner can reset that); when it is used up, calls return `budget_exhausted` (HTTP 429, the
  message says which limit). Captions, table cells, equations, figure descriptions, the abstract and
  `verify_claim` quotes and rationale count too: beyond the budget such a field comes as `null` with
  `<field>_withheld: true`, while labels, pages, addresses, figure images and verdict labels always
  come. `get_paper_text` / `get_paper_pdf` answer `confidential` (HTTP 403). Every call is audited
  either way.
- **Questions always work.** `ask_paper` lets the server's model read the whole paper, confidential or
  not, and answer your question: facts, methods, results, comparisons, a summary of the paper or of any
  part. It costs no excerpt budget and works when that is used up, so prefer it to collecting excerpts
  when you want to know what a confidential paper says. Only a request for a confidential paper's text
  itself (verbatim, sentence by sentence, translated or encoded passage by passage) comes back as
  `status: refused`; ask what the passage says instead. The answer names the items it rests on: it is a
  model's reading, so check what you build on with `verify_claim` or the linked passage.
- **Sources follow the same rule.** The project's sources (code, data, notes, web links, HTML artefacts,
  images; see "The project's sources") start open and come whole; a source a member marks confidential
  comes only as capped excerpts against a per-user, per-source 24 h budget, never raw. `search_sources`
  charges its snippets of confidential sources to the same budget and finds nothing in a confidential
  source whose budget is used up, nor in a confidential image.
- **Only the project's papers exist.** Papers of other projects — even of the same user — are
  `not_found`, even if another project holds the same paper openly.
- **Papers must be analysed.** Otherwise tools return `not_ready` (HTTP 409) with a hint;
  `paper_status` tells the state.
- **A partial analysis says so.** A ready paper analysed without GROBID has its sentences, figures and
  tables, but no section structure, parsed references or in-text citations: `find_paper`,
  `paper_status`, `paper_overview` and `list_references` then carry `missing_layers` and a `note`, and
  `list_project_papers` its `missing_layers`. Tell the user instead of concluding the paper cites nothing;
  an admin can re-analyse it.
- **Cite by address.** Every piece has an `address` such as `arxiv:2401.01234#fig:3` and a `link`
  that opens the project's reader with the item highlighted; hand the link to the user.
- **People decide.** Only people verify claims, mark papers or sources confidential, manage members, share
  links and tokens, or archive the project; no tool does that.

## Getting started

1. `get_project` (projects:read) names the project, your role, whether it has a manuscript and its
   `git_clone_url`; `list_project_papers` (read) lists its literature.
2. Papers: `find_paper` → `paper_overview` → `list_figures` / `list_tables` / … → `get_figure`,
   `get_table`, `search_paper`, `get_passage`; across all papers `search_papers`.
3. Manuscript: `list_project_files` → `read_project_file` (note its `sha256`) → `edit_project_file`
   (unique `find`) or `write_project_file` with `expected_sha256` → `compile_project` →
   `get_project_diagnostics`.
4. Every sentence about the literature gets its evidence: `cite_item` or `link_evidence` (see
   [Linking evidence while writing](#linking-evidence-while-writing)).

## Tools

| Tool | Scope | Arguments | Returns |
|---|---|---|---|
| `get_agent_guide` | any | – | this guide (`guide`, Markdown) and its REST `url` |
| `find_paper` | read | `query`, `limit` | the project's papers (ref, title, authors, year, state, link) |
| `register_paper` | register | `identifier` | adds the paper to the project (confidential until you upload its PDF yourself): paper, `created`, hint |
| `paper_status` | read | `paper` | state, hint (`missing_layers`, `note` for a partial analysis) |
| `paper_overview` | read | `paper` | metadata, abstract, outline, item counts (`missing_layers`, `note`) |
| `list_figures` / `list_tables` / `list_equations` | read | `paper` | key, label, caption/LaTeX, page |
| `list_references` | read | `paper` | parsed references, `in_project`: the project paper each one is (by DOI, arXiv id, or title and year; `missing_layers`, `note` when none were parsed) |
| `get_figure` | read | `paper`, `figure` (`3`, `Figure 3`, `fig:3`) | PNG image + caption, page, link |
| `get_table` | read | `paper`, `table`, `include_image` | Markdown cells + caption (+ PNG) |
| `get_reference` | read | `paper`, `ref` | one parsed reference, `in_project` as above |
| `search_paper` | read | `paper`, `query`, `k` | matching sentences (capped for confidential papers). Answers within about 40 s even when the model server is busy (then from keyword matching alone); parallel calls do not wait for each other. A client timeout of 60 s is enough |
| `get_passage` | read | `paper`, `item` (`s:412` or `sec:2.1`), `around` | sentences (capped for confidential papers) |
| `find_statement` | read | `paper`, `text` | where a quoted sentence is (key, page, link) |
| `verify_claim` | verify | `paper`, `claim` | `supported`/`partially`/`refuted`/`not_found`, rationale, evidence quotes with links; or `job_id` with `status: running` after ~60 s (poll `verify_status`); or `status: failed` with `error` when the model server could not answer (try again later) |
| `verify_status` | verify | `job_id` | the finished verdict or the job state |
| `ask_paper` | read | `paper`, `question` | `answer` in the model's own words with item keys in brackets, `evidence` (their addresses, pages, links); `sections_read` and `sections_unread` (what the answer rests on; normal for a question about one place, for a statement that something is *not* in the paper look at `sections_unread`); `partial` with a `note` when reading stopped early, `wording_withheld` when copied passages were cut out; `status: refused` for a request for a confidential paper's text; `job_id` with `status: running` after ~60 s (poll `ask_status`), or `status: failed`. At most `ASK_PER_HOUR` (60) questions per user and hour |
| `ask_status` | read | `job_id` | the finished answer or the job state |
| `search_papers` | read | `query`, `k` | best sentences across the project's analysed papers (capped for confidential papers) |

`paper` accepts a DOI, arXiv id, `sqa:` id, paper uuid, DOI/arXiv URL or exact title.

## The project

Project tools work on the token's project and take no `project` argument. The token acts as its
user with the user's current role there; writes need the **editor** role. File and build tools
need a manuscript: a "literature only" project answers `no_manuscript` (HTTP 409). Edits are
applied **directly** to the live document (no review step), attributed to the token (origin
`token`) and land in the project's git history. Every call is audited with its `project_id`.
Project text is the user's own writing and is not charged against the paper budget. Claim evidence
in `list_project_claims` comes with its item text: whole for open papers, charged against the paper's
excerpt budget for confidential ones (`text: null`, `text_withheld: true` once it is spent); evidence
notes are internal. `sqa-refs.bib` (`read_project_file`, a git clone) lists every project paper,
confidential ones included, so a local build resolves every `\cite`.
Evidence can only name items of the project's papers or spans of its sources (`src:…`, `file:…`).

| Tool | Scope | Arguments | Returns |
|---|---|---|---|
| `get_project` | projects:read | – | the project (id, slug, title, your role, `manuscript`, paper count, `git_clone_url`) |
| `list_project_files` | projects:read | – | files (path, kind, `generated` = read-only) |
| `read_project_file` | projects:read | `path`, `start_line`, `end_line` | lines (1-based, inclusive; at most 400 lines / 40k chars per call), `total_lines`, `sha256` (the file's version) |
| `write_project_file` | projects:write | `path`, `content`, `expected_sha256` | replaces the whole file (created if missing) as a minimal diff, so comments and claims survive; with `expected_sha256` a file changed since you read it answers `conflict` (HTTP 409) instead of being overwritten |
| `edit_project_file` | projects:write | `path`, `find`, `replace`, `expected_sha256` | exact find/replace; `find` must occur exactly once (`no_match` / `ambiguous`, HTTP 409, nothing changes); edits elsewhere meanwhile survive, `expected_sha256` refuses any change since the read |
| `edit_project_files` | projects:write | `edits`, `expected_sha256` | several exact find/replace edits `[{path, find, replace}, …]` (≤ 200, across files) applied all or none: each `find` must occur exactly once in its file as it is before the call and edits of one file must not overlap, else nothing changes and the error names the edit (`no_match`, `ambiguous`, `overlap`, HTTP 409); `expected_sha256` = `{path: sha256}`; returns per file `sha256`, edited `lines`. Use it for a cut across files instead of many single edits |
| `compile_project` | projects:read | `main_path`, `wait` | compiles the main file or the root document `main_path`; `wait` true (default) blocks up to ~90 s and returns the build (status, counts, diagnostics), false returns the running build at once (poll `get_project_build`); unchanged sources return the existing build |
| `get_project_build` | projects:read | `number`, `main_path` | a build: status (`running`, `success`, `failed`, `error`, `timeout`), counts, diagnostics, artifact URLs; default the newest build of the main file or `main_path` |
| `get_project_diagnostics` | projects:read | `main_path` | errors and warnings of the latest build of the main file or `main_path` |
| `get_project_build_log` | projects:read | `number`, `main_path`, `offset` | the raw log (`.log`, `.blg`, latexmk output), 100k characters per call; `next_offset` continues |
| `get_project_pdf` | projects:read | `number`, `main_path` | the compiled PDF of the manuscript, base64 (at most 25 MB; larger ones via REST `pdf_url`) |
| `list_compile_targets` | projects:read | – | root documents: the main file (`main: true`) and every other `.tex` file with `\documentclass` |
| `set_project_main_file` | projects:write | `path` | makes a root document the project's main file (editor role) |
| `get_project_word_count` | projects:read | `main_path` | texcount of the main file or `main_path` with its includes |
| `list_project_claims` | projects:read | – | claims: anchored passage (path, quote), kind, cite keys, status, evidence (address, locator, item text; confidential text charged to the budget) |
| `add_claim_evidence` | projects:write | `claim`, `paper`, `item_key`, `note` | links an item of a project paper (`arxiv:…#s:12`, or `paper` + `item_key`) or a source span (`src:eval-py#L10-L42`, `file:code/eval.py#L10-L42`) to a claim |
| `get_paper_bibtex` | projects:read | `paper` | the paper's BibTeX entry exactly as in `sqa-refs.bib` (`mode` managed), or its entry in a user .bib (`mode` user, `bib_path`, `line`, read-only); `key`, `cited` |
| `set_paper_bibtex` | projects:write | `paper`, `bibtex`, `rename_citations` | replaces the entry for this project (exactly one entry, values as BibTeX for LaTeX: write `\&`, `\%`, `\_`; `invalid_bibtex` with `Line N:`); a paper cited through a user .bib entry answers `defined_in_user_bib` with that file and line (edit it there, or delete it there and set this entry with the same key); a new key must be free (`key_taken`); a cited key needs `rename_citations=true`, which rewrites its `\cite`s in every .tex file (else `key_cited`, nothing changes) |
| `move_bib_to_literature` | projects:write | `path`, `confirm`, `add_to_bibliography`, `keys` | moves the papers of a user .bib into the literature under the keys the text cites. Without `confirm` only the plan: `rows`, `problems`, `loads` and `asks` (sqa-refs must be added to those documents). Entries leave the .bib only when the documents load sqa-refs already or `add_to_bibliography=true`; ask your user before that. Otherwise they are copied (`copied_only`). `kept` names entries that stayed and why |
| `cite_item` | projects:write | `path`, `paper`, `item_key`, `after` or `offset`, `quote` | cites an item of a project paper in a `.tex` file in one call: gives the paper its BibTeX key, inserts `\cite{key}` right after the unique text `after` (or at `offset`; appended to a `\cite` directly before it instead of nesting), and links the sentence as a citation claim with the item as evidence (a claim already covering the place gets the evidence). `quote: true` inserts the item's text as a quotation (`\enquote{…}` with csquotes, else ``` ``…'' ```, at most 400 characters) and is charged against the excerpt budget. Returns `key`, `claim_id`, the inserted `range` and the `claim_range` |
| `link_evidence` | projects:write | `path`, `quote` (or `start`/`end`), `evidence` (list of addresses), `note` | links a passage you wrote to its evidence: `quote` is the exact text the evidence supports (the sentence, or for a citation the clause it is attached to), unique in the file; creates the claim (or adds to the claim already covering it) and queues the checker. Returns the claim with its `review` and `check` |
| `list_claim_reviews` | projects:read | `filter`, `path`, `group`, `ids`, `start_line`, `end_line` | the Verify queue in reading order: per claim the sentence, evidence addresses, the people's `review` (`unverified`, `verified`, `rejected`, `changed` = its sentence or evidence changed since the review, with `changed: {text, evidence: [{address, change: added|removed|new_version}]}` saying which, `orphaned` = its sentence was deleted, never counted as verified until you `reattach_claim` it; `note`, who, when), the checker's verdict (`supports`, `partly`, `does_not_support`, `cannot_judge`, decisive address, and for a `partly` claim perhaps a `proposal`: an item of a cited paper that together with the linked evidence supports the sentence, given as `address`, `paper_ref`, `item_key`, `title`, `page`; and `cites`: works an evidence sentence itself cites, `{evidence, marker, name, in_project}` with the project paper's ref or null — that evidence may only report what the cited work found, the verdict does not count it; claims with confidential evidence leave it out) and its `group_id`; plus the passages marked as needing evidence that no claim with evidence covers yet (`type: statement`, with the mark's `note`, `written_via`, `set_by`). `filter`: `open` (default), `unverified`, `changed`, `orphaned`, `rejected`, `verified`, `disagrees`, `unsupported`, `all`; `group` (a validation group's id or name, or `none`) limits items and counts to one group; `ids` (at most 200 claim or statement ids) returns only those, with the counts of the whole queue. `start_line`/`end_line` (with `path`) return only the passages touching those lines, e.g. the paragraph you just edited (counts stay those of the path). `counts`: one per filter (`verified` = currently verified, i.e. not changed since), plus `reviewed_verified` / `reviewed_rejected` (people's states, changed or not) and `changed_evidence_only` |
| `mark_needs_evidence` | projects:write | `path`, `quote`, `note` (optional) | marks a passage as needing evidence: `quote` is its exact text, unique in the file; `note` says why or what is missing. Listed in `list_claim_reviews` (`unsupported`) until claims with evidence cover it (together at least half of it, every `\cite` in it inside one of them). Marking the same passage again returns the existing mark (`existing: true`). Returns `statement` (the mark's id) |
| `remove_needs_evidence` | projects:write | `statement`, `reason` (optional, kept in the audit log) | removes a mark, e.g. when the passage describes your own work; the text stays |
| `dismiss_checker_proposal` | projects:write | `claim`, `reason` (optional, kept in the audit log) | drops the checker's `proposal` for that claim; the item is never proposed or attached again for it. To take the proposal instead, read the item (`get_passage`), then `add_claim_evidence` with its address |
| `find_cited_quotes` | projects:write | `paper`, `sentence` (s:N), `reference` (ref:M, the entry its marker names), `claim` (optional) | adds the cited work to Literature when the project lacks it (DOI, else arXiv id, else title) and searches it for the passages that back the citing sentence; with `claim` they become its `proposals`. `status` waiting (no analysed PDF yet: it runs once one is uploaded) or running |
| `get_cited_quotes` | projects:read | `search` | a search's `status`, the judge's `label` and `rationale`, `passages` as addresses (read them with `get_passage`: a confidential work only as capped excerpts) |
| `dismiss_evidence_proposal` | projects:write | `claim`, `proposal` (its id in `proposals`), `reason` (optional, kept in the audit log) | drops a passage proposed from a cited work; it is not proposed again. To take it, `add_claim_evidence` with its address |
| `request_claim_check` | projects:write | `claims` | queues the checker for these claims (empty: every claim whose sentence or evidence changed); read the verdicts with `list_claim_reviews` |
| `replace_claim_evidence` | projects:write | `claim`, `evidence` | sets the claim's evidence to exactly these addresses (papers and sources) |
| `remove_claim_evidence` | projects:write | `claim`, `address` | removes one evidence item (a source address matches whatever version it is at now) |
| `update_claim` | projects:write | `claim`, `kind`, `cite_keys`, `note` | changes kind, cite keys or note |
| `delete_claim` | projects:write | `claim` | deletes the claim (editor role; the text and its review history stay) |
| `reattach_claim` | projects:write | `claim`, `path`, `quote` | moves the claim to the sentence `quote` (exact, unique); it keeps its evidence |
| `list_validation_groups` | projects:read | – | the validation groups in order: name, description, `progress` (total, unverified, verified, rejected, changed; the checker's supports / partly / does_not_support / cannot_judge / pending; unsupported) and the people's `signoff` (`none`, `signed`, `changed` = a member changed since; note, who, when); plus the `ungrouped` counts |
| `create_validation_group` | projects:write | `group`, `description` | creates a group named `group` (unique in the project, case-insensitive) at the end of the order |
| `update_validation_group` | projects:write | `group`, `new_name`, `description`, `position` | renames, describes or moves a group (`group`: id or name; `position`: 0-based place) |
| `delete_validation_group` | projects:write | `group` | deletes the group; its claims become ungrouped |
| `assign_claims_to_group` | projects:write | `claims`, `group` | puts claims (ids, at most 500) into the group (id or name); `group` null or empty ungroups them; a claim is in at most one group |
| `export_validation_report` | projects:read | `group`, `format` | the validation report of one group (id or name) or of all: sign-off and counts per group; per claim sentence, file:line, review, checker verdict and rationale, evidence with address, version, BibTeX key and excerpt. `format` `md` (default), `tex`, `html` (text in `content`) or `zip` (`content_base64`, with `evidence/`). Confidential evidence is listed with its excerpt withheld |

Generated files such as `sqa-refs.bib` are read-only (`read_only`, HTTP 409). A typical edit loop:
`read_project_file` → `edit_project_file` with a `find` long enough to be unique →
`compile_project` → fix what `diagnostics` reports (`get_project_build_log` for the full log,
`get_project_pdf` for the result). The PDF and log are the project's own output, not library text,
so they are not charged against the paper budget.

### Linking evidence while writing

A person checks every sentence about the literature against its evidence in the app's Verify mode.
Help them:

1. **Link every sentence you write that states something about the literature** — what other work
   did, found or claimed — whether it cites or not. Find the evidence with `search_papers` (the
   sentence as query), `search_paper` or `find_statement`; then `link_evidence` with the exact text
   and the item addresses, or `cite_item` to insert the `\cite` and link in one call.
   **Anchor the claim on what the evidence supports.** A sentence that reports other work links
   whole. In a sentence where a citation backs only one term or clause, link that clause with its
   `\cite`, not the whole sentence: the rest is your own contribution, which the cited paper cannot
   show. In "To show that NOTE can be used to evaluate architectural methods, we apply chaos
   engineering~\cite{basiri2016}: it injects production faults into a running system and checks an
   invariant, here convergence." link `chaos engineering~\cite{basiri2016}: it injects production
   faults into a running system` — that NOTE is evaluated with it and that the invariant is
   convergence are yours. One item per fact the passage states. The checker judges a citation by the
   words it is attached to either way, and names the part it checked (`check.checked`).
2. The **checker** (an internal model) judges each link a few seconds later: `supports`, `partly`,
   `does_not_support`, `cannot_judge`. It may add better evidence from the cited papers itself
   (`added_via: checker`). Nothing marks your text on its own: a statement you cannot back yet,
   `mark_needs_evidence` it (with a note on what is missing) so a person sees it in Verify, and link it
   later. People mark passages too; a mark on your own contribution you may `remove_needs_evidence`.
3. Read `list_claim_reviews` (`filter: rejected`, `changed`, `disagrees`, `unsupported`): fix what
   the reviewers' notes say — rewrite the sentence (`edit_project_file`) or
   `replace_claim_evidence` — then `request_claim_check`. A fixed claim shows as *changed* to the
   reviewer.
4. You can never set a review state: only people verify (`verified` / `rejected`).
5. **Organise claims into validation groups** — the units a person signs off (an RQ, the threats to
   validity, the numbers of the evaluation): `create_validation_group`, `assign_claims_to_group`,
   and follow `list_validation_groups`. Only people sign a group off, once every claim in it is
   verified; a sign-off shows `changed` when a member changes afterwards. You can never sign off.

Evidence of confidential papers can be linked and cited too; `list_project_claims` gives its text
charged against your excerpt budget for that paper, the other claim views show it as address and page
position.

Sentences that rest on the project's own code, results or a recorded decision get **source evidence**
the same way: `link_evidence` with `src:<key>#L10-L42` (code, notes, logs), `src:<key>#row:3` or
`#cell:3:f1` (tables), `src:<key>#key:/rq1/precision` (JSON), or `file:<path>#…` (a project file; it
becomes a source when first cited). The checker judges code by what the cited lines do (with
their line numbers); notes are verified by people only (`cannot_judge` "notes are verified by people").
When a source gets a new version, its evidence follows: a span that only moved advances silently, a
changed span makes the claim `changed` (re-review), a span whose lines are gone is `lost` (re-attach it).
Images are cited by a rectangle in pixels, `src:<key>#rect:x0,y0,x1,y1`; the checker judges them only
when the server has a vision model, otherwise people do (`cannot_judge` "images are verified by
people"). Verdict labels and evidence addresses
are always shown; the checker's rationale for claims whose evidence is all non-confidential, and for
claims with confidential evidence when it quotes none of that evidence (otherwise it is left out:
ask a member to read it in Verify).

## The project's sources

Sources are evidence beyond papers: **code** (an upload, or a project file such as `code/eval.py`),
**data** (results tables `.csv` / `.tsv`, `.json`, logs `.log` / `.txt` / `.out`; uploads and project
files of these types become data), **notes** (Markdown written in the tool), **web links** (a page
fetched by the server), **HTML artefacts** (pages you publish) and **images** (PNG, JPEG or WebP
≤ 20 MB and 50 Mpx, no SVG; an upload or a project file such as `figures/plot.png`). Each is stored as
immutable versions named by their content hash; evidence cites a span of a version,
`src:<key>@<version>#<selector>` (`<version>` = 12 hex digits; input may leave it out for the head or
say `@v3`). Selectors: `L10` / `L10-L42` (lines of code, notes and logs), for notes also `p:2`
(paragraphs); tables `row:3-7` (data rows from 1, header excluded), `col:f1` or `col:2`, `cell:4:f1`;
JSON `key:/rq1/precision` (a JSON pointer); for web links `p:2` (blocks), `s:3` / `s:3-5` (sentences)
and `sec:1` (a heading and its section) of the page's extracted text, and for plain-text and code links
`L10-L42` (lines; a code file fetched by URL is cited by lines like an uploaded one); for HTML artefacts `el:<id>` (an
element); for images `rect:x0,y0,x1,y1` (pixels, top-left origin); none = the whole source. A new
image version keeps a rectangle if the size is unchanged (the claim turns `changed` only when the
pixels inside it changed) and loses it if the image was resized. Writes need the editor role; uploads
and link fetches count against the upload allowance.

**Name a source briefly.** `filename` of `upload_source` is the file's own name with the extension last
(`AppConfig.kt`, `results.csv`): it makes the key and decides the kind, the format and the syntax
highlighting. Where the file is from (repository, commit, folder) goes into `detail`, with ordinary
slashes: `filename: "AppConfig.kt"`, `detail: "shop@e581935/platform/backend"` is shown as
*AppConfig.kt (shop@e581935/platform/backend)*. Files of the same name are fine: their keys get `-2`,
`-3`, and the detail tells them apart. A detail in brackets at the end of `filename` is split off the same
way. To correct a detail, upload the same bytes with the source's `key` and the new `detail`: that makes
no new version, and the name and key stay.

A table's rows follow new versions by their content, or by the columns you name with
`set_source_row_key`; columns follow by header name. The checker compares every number of a sentence
with the evidence (cited data and the text of cited items) at the precision the sentence writes it:
rounding and % ↔ fraction (70.2 % matches 0.702), scale words (*1.1 million* matches 1,085,074), and a
hedged integer is precise to its last non-zero digit (*about 354,000* matches 353,727; a bare *354,000*
does not). Fractions in words (*a fifth*) and unit conversions are not matched: write the number. A
number missing there caps the verdict at `partly`; the check then shows `numbers: {matched, missing}`
and `capped_by: numbers`, apart from the rationale.

A web link is fetched in the background by the server's worker (HTML, plain text, Markdown, CSV, JSON,
code ≤ 10 MB; a PDF belongs in the literature as a paper). Only the URL leaves the server: public `http`/`https`
hosts on ports 80/443, no internal addresses. `add_source` with `url` answers at once with
`fetch.state` `queued`; poll `get_source` until `done` (then cite its sentences) or `failed`
(`fetch.error` says why). `refetch_source` takes a new snapshot: a cited passage found again unchanged
keeps its claims as they are, a changed one marks them `changed`, a vanished one `lost`.

| Tool | Scope | Arguments | Returns |
|---|---|---|---|
| `list_sources` | projects:read | – | sources: key, kind, name, `detail` (where it is from), `path` (project file), head version (`version`, `seq`), citing claims (`current`, `lost`), `confidential` |
| `get_source` | projects:read | `source` | one source with its versions (newest first) and the evidence citing it (claim, address, `state`, `prev_version` / `prev_selector` when the span changed) |
| `read_source` | projects:read | `source`, `selector`, `version`, `include_raw`, `offset`, `limit` | numbered `lines` of the span (default the whole head version), its `locator` and the `address` to cite; data comes as a window (`offset`, `limit` rows, JSON children or lines) with `data`: a table's `header`, `rows` `{no, cells}`, `rows_total`, `more`; a JSON node's `children` with their pointers; tables number line 0 as the header; HTML artefacts also their `elements`. `include_raw`: the bytes as base64 (open sources only). Images: no `lines`; open ones bring the region as PNG (`image_base64`, at most 2048 px a side) and `vision` (what a vision model said about it); confidential ones only `locator` and `meta`, never pixels. Confidential sources: capped excerpts (`truncated`), budgeted, never raw, no `data` |
| `search_sources` | projects:read | `query`, `kind`, `source`, `limit` | units of the sources' head versions that contain all words of `query` (up to 8, case-insensitive; `limit` ≤ 50, default 20): lines of code, notes and logs (`L<n>`), table rows (`row:<n>`, cells joined by ` \| `), JSON scalar values (`key:<pointer>`, shown as `<pointer>: <value>`), web sentences (`s:<n>`; lines `L<n>` of code links), the innermost matching element of an HTML artefact (`el:<id>`), what a vision model said about an image (whole, or `rect:…`). Each hit: `source`, `kind`, `name`, `unit`, `selector`, `address` (to cite), a short `snippet`; `read_source` gives the whole unit. Confidential sources: capped snippets charged to their budget (`truncated`), confidential images none |
| `upload_source` | projects:write | `filename`, `content_base64`, `key`, `detail` | a code file (UTF-8 text ≤ 2 MB), data file (CSV/TSV, JSON, log; ≤ 25 MB here) or image (`.png`, `.jpg`, `.webp`) as a new source (a `.html` name: an HTML artefact), or with `key` a new version of that upload (identical bytes make no version) |
| `set_source_row_key` | projects:write | `source`, `row_key` | names the columns that identify a table's rows across versions (they must be unique in the head); empty clears it |
| `add_source` | projects:write | `project_file`, `url` | exactly one: `project_file` makes a project file a source (code; a data file or image by its extension; snapshotted now; edits become versions when it is cited again or the checker runs); `url` adds a web link and queues its fetch (`fetch.state`; `existing` when the project has the link already) |
| `refetch_source` | projects:write | `source` | queues a new fetch of a web link (one at a time); identical bytes make no version, only a new fetch date |
| `publish_artefact` | projects:write | `html`, `title`, `key` | one self-contained HTML document (UTF-8 ≤ 5 MB) as a new artefact, or with `key` a new version of that HTML source; returns the source, its citable `elements` (ids, or generated keys such as `p.3`, `tr.12`, with their static text) and `external_refs`, which are **blocked at view time** |
| `write_source_note` | projects:write | `text`, `title`, `source` | a note (Markdown ≤ 200 kB) as a new source, or with `source` a new version of that note |
| `remove_source` | projects:write | `source` | removes the source; its key stays reserved and its evidence becomes `lost` (claims show `changed`) |

**HTML artefacts** are shown to people in a sandboxed frame without network: inline scripts and styles
run, everything external (`src`/`href` to http(s), `@import`, `url(http…)`) is blocked, so embed images
and fonts as `data:` URLs. The checker judges only an element's **static text** (the page as written,
scripts and styles dropped); text your scripts render is `cannot_judge`, so put the numbers a sentence
cites into the HTML itself and give that element an `id`. Evidence follows a new version by `id`
(generated keys by position and text); an `id` that is gone makes the evidence `lost`. `read_source`
on an artefact also lists its `elements`; `upload_source` with a `.html` file name makes one too.

## Files, review, history and settings

Everything a member does in the editor has a tool, except what is deliberately left to people
(members, share links, tokens, archiving or deleting the project, confidential flags, the internal
chat and its reports). Passages are named by `path` plus a `quote` that occurs exactly once in the
file. Binary files travel as base64 (at most 25 MB; larger ones as multipart
`POST <base>/api/projects/{id}/files/upload` with the same token); uploads count against 120 per user
and hour. Anything over a few hundred kB is better sent as multipart over REST with the same token
than as base64 through MCP (a base64 argument passes through your context): project files as above,
paper PDFs as `POST <base>/api/projects/{id}/papers/upload` (form fields `file`, optional `paper_id`),
sources as `POST <base>/api/projects/{id}/sources/upload` (`file`, optional `key` and `detail`), e.g.
`curl -H "Authorization: Bearer $TOKEN" -F file=@paper.pdf <base>/api/projects/{id}/papers/upload`.

| Tool | Scope | Arguments | Returns |
|---|---|---|---|
| `create_project_folder` | projects:write | `path` | creates the folder and missing parents |
| `upload_project_file` | projects:write | `path`, `content_base64`, `filename` | stores a binary or text file at `path` (replacing one there); a `.zip` unpacks below `path` unless `path` ends in `.zip` |
| `move_project_file` | projects:write | `path`, `new_path` | renames/moves a file or folder (the main file setting follows) |
| `delete_project_file` | projects:write | `path` | deletes a file or a folder with its contents |
| `search_project` | projects:read | `query`, `regex`, `case`, `word`, `include`, `exclude`, `max_matches` | matches grouped by file with line and context (like the search panel) |
| `replace_in_project` | projects:write | `query`, `replacement`, `regex`, `case`, `word`, `include`, `exclude`, `expected_total` | replaces in all files or none; `expected_total` guards against changes since the search |
| `project_outline` | projects:read | `main_path` | headings in reading order through `\input`/`\include` with path, line, label |
| `find_pdf_for_source` | projects:read | `path`, `line`, `main_path`, `build` | SyncTeX forward search: page, x, y and rect (PDF points, top-left origin); `exact` {start, end} of the line's text once the build's position build is ready |
| `find_source_for_pdf` | projects:read | `page`, `x`, `y`, `main_path`, `build` | SyncTeX inverse search: the source path and line under a point of the PDF |
| `update_project_settings` | projects:write | `title`, `description`, `spell_language`, `engine`, `auto_compile`, `track_changes` | changes the given settings (main file: `set_project_main_file`; `track_changes`: everyone types tracked changes) |
| `add_spelling_words` | projects:write | `words` | adds words to the project's spell-check dictionary |
| `list_comments` | projects:read | `resolved`, `path` | comment threads with their passage and comments (default: open ones) |
| `get_annotation_origin` | projects:read | `anchor` | what a thread or claim was first written about: the git snapshot of that moment with the passage and lines around it (`anchor.original_quote` has the original words) |
| `add_comment` | projects:write | `path`, `quote`, `body` | opens a thread on the passage |
| `reply_comment` | projects:write | `thread`, `body` | replies to a thread |
| `resolve_comment` | projects:write | `thread`, `reopen` | resolves (or reopens) a thread |
| `update_comment` | projects:write | `comment`, `body`, `delete` | edits or deletes one of your own comments |
| `reattach_comment` | projects:write | `thread`, `path`, `quote` | re-attaches a thread whose passage was lost |
| `list_suggestions` | projects:read | `status` | suggested and tracked changes (default: pending); `tracked` = typed with track changes on, `author` names its author |
| `propose_edit` | projects:write | `path`, `find`, `replace`, `rationale` | a suggestion for a person to accept instead of a direct edit |
| `revise_suggestion` | projects:write | `suggestion`, `replace`, `path`, `quote` | a new version of your own pending suggestion (and with `path` + `quote` a new passage); no change left withdraws it |
| `withdraw_suggestion` | projects:write | `suggestion` | deletes your own pending suggestion |
| `review_suggestion` | projects:write | `suggestion`, `decision` (`accept` \| `reject`) | applies or rejects a suggestion; changed text makes it `stale` |
| `review_all_suggestions` | projects:write | `decision`, `path`, `author` (user id or `agent`) | accepts or rejects every pending suggestion (of a file / an author); stale ones are skipped and counted |
| `reattach_suggestion` | projects:write | `suggestion`, `path`, `quote` | re-attaches a pending or stale suggestion |
| `list_history` | projects:read | `limit`, `path`, `skip` | commits, newest first, with changed files; `skip` = how many you already have |
| `get_history_diff` | projects:read | `sha`, `path` | the commit's unified diff (capped) |
| `read_file_at_version` | projects:read | `sha`, `path`, `start_line`, `end_line` | a text file as it was at that commit |
| `restore_version` | projects:write | `sha`, `paths` | brings files (or the whole project) back as live edits; itself a commit |
| `list_versions` | projects:read | – | named versions (git tags `v/1`, `v/2`, …) |
| `create_version` | projects:write | `label` | snapshots now and names it |

**Diagrams.** A `.hyl` file is a [HyLiMo](https://github.com/hylimo/hylimo) diagram: SyncScript text
that members edit as text and as a picture. Write it like any text file; its first lines may say where
its PDF goes, `// export: figures/architecture.pdf` (default: the `.pdf` beside it; `// export: none`:
no PDF), and LaTeX includes that PDF (`\includegraphics{figures/architecture.pdf}`). The PDF is
rendered in a member's browser, not on the server: one that has the project open re-renders a PDF
older than its source by itself. To have it at once, render it yourself
(`npx @hylimo/cli -f diagram.hyl -o diagram.pdf`) and store it with `upload_project_file`.

A `.drawio` file is a [draw.io](https://www.drawio.com) diagram in draw.io's uncompressed XML
(`<mxfile>` → `<diagram>` → `<mxGraphModel>` → `<root>` of `<mxCell>`s; the first two cells are
`<mxCell id="0"/>` and `<mxCell id="1" parent="0"/>`, shapes are `vertex="1"` cells with an
`<mxGeometry x y width height as="geometry"/>`, connectors `edge="1"` cells with `source` and
`target`). Members edit it in draw.io and as XML; edit it with the file tools, one element per line
keeps your edits small. Its PDF target is an XML comment at the top,
`<!-- export: figures/architecture.pdf -->` (default: the `.pdf` beside it; `none`: no PDF). The PDF
is rendered in a member's browser like a HyLiMo PDF; to have it at once, export it with draw.io
desktop (`drawio -x -f pdf --crop -o diagram.pdf diagram.drawio`) and store it with
`upload_project_file`.

## The project's literature

Literature tools see all of the project's papers (`confidential` marks the ones readable only as
capped excerpts); only members flip that flag. Adding and changing needs the `register` scope and
the editor role.

**A paper you add starts confidential unless you upload its PDF yourself.** `register_paper`,
`import_bibtex` and `assign_citation_key` with a DOI/arXiv id add papers without PDF; they start
confidential, because a PDF a member uploads for them later (often a licensed copy) must not reach
agents whole by default. If you can get the PDF, upload it with `upload_paper_pdf(paper=…)`: then
the upload rule decides, so a paper you registered by DOI or arXiv id opens (read it whole), one
registered by title only stays confidential. A PDF a member uploads keeps the paper confidential until
a member opens it, and a member's decision is never changed by a later upload of yours.

| Tool | Scope | Arguments | Returns |
|---|---|---|---|
| `get_paper_text` | read | `paper`, `start`, `limit` | a non-confidential paper's full text: every item (sections, sentences, figures, tables, equations, references) in reading order with key, page, address; `next_start` continues |
| `get_paper_pdf` | read | `paper` | a non-confidential paper's PDF, base64 (≤ 50 MB); also `GET <base>/api/v1/agent/paper.pdf?paper=…` |
| `list_project_papers` | read | `state`, `q` | the literature: ref, title, authors, year, state (`registered` = PDF missing), BibTeX key, note, claim count |
| `upload_paper_pdf` | register | `content_base64`, `paper` | the PDF of a project paper (`paper`; one you added without PDF opens if it has its DOI/arXiv id), or a new paper (confidential) or the one with the same bytes; analysis runs in the background (`paper_status`) |
| `import_bibtex` | register | `text` | links matched papers, registers new ones (without PDF, confidential), skips ambiguous ones and entries that are no paper (websites, software); counts, `skipped_keys` and the `problems` of the file (duplicate keys or fields, unreadable entries, with their line) |
| `set_paper_note` | register | `paper`, `note` | the project's note on a paper |
| `remove_project_paper` | register | `paper` | removes the paper from the project (its key stays reserved) |
| `list_unresolved_citations` | projects:read | – | `\cite` keys no .bib file defines, with their sites (path, line) |
| `assign_citation_key` | projects:write | `paper`, `key` | gives a project paper (or a DOI/arXiv id, added to the literature) its key in `sqa-refs.bib`; `key` asks for exactly that key (`key_taken`, `paper_has_key`: HTTP 409) |

Finding evidence for a sentence: `search_papers` with the sentence as `query` (capped and budgeted
for confidential papers), then `cite_item` or `link_evidence` with the address. Marking papers
confidential and the reader pages stay with members.

## Git

For bulk file work (many files, new sections, generated figures) clone the project: `get_project`
returns `git_clone_url` (`<base>/git/<slug>.git`); the user name is the token's user, the password
the token (scope `git`). Keep the token out of `.git/config`, e.g. with a credential helper that
reads it from the environment; put an empty `credential.helper=` before that helper, or a git login the
user saved on this computer answers first and you push as them. A push is merged three-way into the live documents, so concurrent
edits survive; a non-fast-forward push is rejected (pull first). Every clone or fetch snapshots the
live state first. Clones leave confidential papers without a confirmed DOI or arXiv id out of
`sqa-refs.bib`.

## REST mirror

```bash
curl -s -H "Authorization: Bearer $SQA_PAPERS_TOKEN" <base>/api/v1/agent/guide
curl -s -H "Authorization: Bearer $SQA_PAPERS_TOKEN" <base>/api/v1/agent/tools
curl -s -H "Authorization: Bearer $SQA_PAPERS_TOKEN" -H 'Content-Type: application/json' \
  -d '{"paper": "arxiv:1706.03762", "claim": "The Transformer uses no recurrence."}' \
  <base>/api/v1/agent/tools/verify_claim
curl -s -H "Authorization: Bearer $SQA_PAPERS_TOKEN" -o fig3.png \
  "<base>/api/v1/agent/figure?paper=arxiv:1706.03762&figure=1"
```

`POST <base>/api/v1/agent/tools/{name}` takes the tool's arguments as a JSON object, checked against
the tool's parameters as over MCP (an unknown or missing argument or a value of the wrong type answers
`invalid`, HTTP 422); images come back base64 in `image_png`. `GET <base>/api/v1/agent/ping` checks a token and names its
`project_id`. Refusals are JSON with a stable `code` (`forbidden`, `not_found`, `not_ready`,
`confidential`, `budget_exhausted`, `invalid`, `conflict`, `audit_failed`, …) and the matching HTTP status.
