# Agent API and exposure limits

External agents reach the same tools through MCP (`/mcp`, Streamable HTTP, stateless) and
REST (`/api/v1/agent/*`). Both authenticate with `Authorization: Bearer sqa_pat_<prefix>_<secret>`.

A token belongs to one project (`api_tokens.project_id`, created under
`POST /api/projects/{id}/tokens` by members with role ≥ editor). The principal carries that
`project_id` (`auth.models.Principal`), `access.tools.Viewer` gets it, and every tool resolves the
project from the token: paper tools see the project's papers (`access.visibility`; confidential
ones only as capped excerpts), project tools take no `project` argument. The token acts as its user with
the user's current role in the project, so leaving the project ends it. Legacy user-wide tokens
(no `project_id`) were revoked by migration 009 and are rejected.

Each tool needs one scope on the token (`read`, `register`, `verify`, `projects:read`,
`projects:write`; `git` is for the git bridge only); `get_agent_guide` is the one tool with scope `any` (`access.tools.ANY_SCOPE`,
`scope_allows`), because a token of any scope must be able to learn how to use the platform. The
complete list with scopes and arguments is the agent guide ([MCP and REST](../agents/mcp)), kept
complete by `test_every_agent_tool_is_documented_in_the_agent_guide.py`.

Every result carries item addresses and a deep link for a person to check.

## Scopes, presets and the setup text

What a scope unlocks, in plain words (the UI shows these as labels and one-line hints; the agent
guide has the tool table):

- `read` (Read papers): the paper tools on the project's papers, under the exposure limits below.
- `register` (Manage literature): add, upload, import and remove the project's papers; the tools
  still demand the editor role.
- `verify` (Check claims): run the claim checker (`verify_claim`); it never marks a claim verified.
- `projects:read` (Read project): the project tools and the token-open project routes, with the role
  capped at `viewer` (`projects.access._via_token`), whatever the user's membership role is.
- `projects:write` (Edit project): the same routes and the writing tools **with the user's own
  membership role** (`viewer`, `commenter`, `editor` or `owner`), so it never grants more than the
  person has. Owner-only decisions stay excluded by [agent parity](agent-parity) (members, share
  links, tokens, archive/delete). It includes `projects:read` (`auth.models.IMPLIED_BY`, used by
  `Principal.has` and `access.tools.scope_allows`; guard
  `test_a_token_that_may_edit_the_project_may_also_read_it.py`), so the REST routes and the read
  tools both accept it. The form still shows them together (`lib/tokenScopes.ts`: ticking write
  ticks read, unticking read unticks write).
- `git` (Git clone and push): HTTP Basic with user name + token on `/git/<slug>.git`
  (`gitrepo.access.by_agent_token`); push needs the editor role.

`POST /api/projects/{id}/tokens` accepts `"scopes": ["all"]` as short for every scope
(`auth.models.ALL_SCOPES`, `auth.tokens.normalise_scopes`); the row stores the expanded list, so a
scope added later never widens an existing token
(`test_a_token_asking_for_all_scopes_gets_every_scope.py`). The token form offers presets
(`SCOPE_PRESETS`): Read only (`read`, `verify`, `projects:read`), Read and edit (the default, all
but `git`), All permissions; any other choice shows as Custom.

**Copy setup for agent** (`components/settings/CopyAgentSetupButton.vue`) copies the text of
`lib/agentSetup.ts` `agentSetupText`: app, MCP (Streamable HTTP) and REST addresses from
`appRoot()`, the guide's URL, the project (title, id, slug), the token as `sqa_pat_<prefix>_<SECRET>`
(never the secret, also not right after creation, so the text can be kept in a file; the agent takes
the secret from `SQA_PAPERS_TOKEN`), one line per granted
scope, the Claude Code command and `mcpServers` entry of `lib/agentClients.ts` (token from
`SQA_PAPERS_TOKEN`), a ping, and with `git` the clone (server's `clone_url`, credential helper that
keeps the token out of `.git/config`). Guard: `agentSetupTextCarriesEverythingAnAgentNeeds.test.ts`.

## Exposure limits

A token may (ADR 10) get a paper its project holds
**non-confidentially** whole; it must never be able to reassemble a **confidential** one.
`access.visibility.whole_paper_allowed(conn, viewer, paper_id)` decides (internal viewers: always;
tokens: non-confidential project papers; share-link guests: never), `access.budget.caps_for` and
`remaining_chars` follow it.

- **Non-confidential project papers**: `get_paper_text` (all items in reading order, paginated),
  `get_paper_pdf` / `GET /api/v1/agent/paper.pdf`, and uncapped excerpt tools; no budget. Calls
  are audited with their characters.
- **Confidential project papers**, per response: at most `EXTERNAL_MAX_SENTENCES` (10) sentences
  and `EXTERNAL_MAX_CHARS` (4000) characters of paper text; per user (all their tokens) and paper:
  `EXTERNAL_BUDGET_CHARS_PER_PAPER` (20000) characters in 24 h, computed from `audit_log`, and at most
  `budget.LIFETIME_SHARE` (25 %) of the paper's text (sentences, captions, tables, equations) over all
  time ([ADR 3](decisions/0003-untrusted-editors) §8): without it a token could reassemble the paper
  over (length / 20 000) days. The lifetime sum starts after the newest reset; only the project's
  owner resets it, per member and paper (Project settings → Agent tokens, `GET` and
  `POST /api/projects/{id}/excerpt-budgets[/reset]`, owner only, never tokens or share links). A reset
  is kept in `excerpt_budget_resets` (who, for whom, how much had been used) and written to
  `audit_log` (`excerpt_budget_reset`). `budget_exhausted` (429) names which limit binds.
- **What counts:** everything that returns paper text: excerpts, and through `budget.Meter` the
  captions (`list_figures`, `list_tables`, `get_figure`, `get_table`), table cells, equations,
  figure descriptions, the abstract (`paper_overview`), `verify_claim` / `verify_status` evidence
  quotes, rationale and dropped-evidence text, the text of confidential evidence items in
  `list_project_claims` (`budget.EvidenceCharger`, ADR 10), and confidential sources' version `meta`
  (`get_source`, `read_source`, charged to the source's budget). A field that no longer fits is
  withheld (`null` plus `<field>_withheld: true`); labels, pages, addresses, figure pixels and the
  verdict label always come. Answers of `ask_paper` are not charged ([below](#questions-about-a-paper)). Bibliography entries are not charged (citations of other works). No
  PDF, no full text (`confidential`, 403).
- Papers of other projects do not exist for tokens (`not_found`), even when another project holds
  the same paper openly.
- Everything else about a confidential paper is visible to tokens and share-link guests
  ([ADR 10](decisions/0010-confidential-protects-the-pdf), 2026-12-20): it is listed with its
  metadata, its BibTeX entry is in every copy of `sqa-refs.bib` (git clones, zip downloads, the raw
  route, `read_project_file`, the search), and claims show it as evidence by address. Guests read no
  paper text at all, open papers included.
- New uploads: `project_papers.starts_confidential` — a PDF without a public identifier (DOI,
  arXiv id) starts confidential; papers a member adds by identifier start open, papers a token adds
  without uploading their PDF itself confidential (a member's later upload keeps them so; the token's
  own upload applies the upload rule: [Ingest](./ingest#the-confidential-flag-at-the-start)). Tokens
  never flip the flag.
- Every call writes an `audit_log` row with its `project_id`, visible to the token owner (the
  token's call log in the project settings) and administrators. See [Audit](#audit).

## Audit

The budget above, the upload allowance (`access.project_tools.limits`) and the `verify_claim` rate
are all counted from `audit_log`, so a call that leaves no row would cost nothing. The row is
therefore part of the call ([ADR 3](decisions/0003-untrusted-editors) §8):

- **Fail closed.** `access.tools.call` runs the tool, charges the budget and writes the row (or one row
  per paper or source it returned text of) in one transaction, under the per-user lock
  (`budget.lock_user`), so check and charge stay atomic. The lock is taken when the call first reads a
  budget (`budget.left`, `budget.source_remaining`), not when it starts (2026-12-20): calls on open
  papers never wait for each other, and a search's embedding and reranking run before the lock, so one
  slow `search_paper` (the model server busy behind the analysis worker) no longer holds up the user's
  other calls. `search_paper` also gives the model server 15 s (embedding) and 20 s (reranking) instead
  of 60 s each and then answers from the keyword arms (`search_file(quick=True)`; guard
  `test_a_tool_call_takes_the_users_budget_lock_only_once_it_reads_a_budget.py`). `verify_claim`
  answers `status: failed` with the error when the judge's model call fails, never without a verdict
  or job (`test_verify_claim_answers_failed_when_the_model_server_fails.py`). `access.audit.record` raises `AuditFailed`
  when the insert fails: the transaction rolls back (the tool's database writes too) and the agent gets
  `audit_failed` (HTTP 500) instead of the answer. The evidence charge of `verify_claim` (its own
  transaction after the verdict) fails the same way: no quotes without their row. This holds for
  every external viewer (tokens, share-link guests); member calls are not audited. Project routes a
  token or share link calls directly (`projects.access.audit`, counted for REST uploads) fail the same
  way before their body runs.
- **Sanitised and capped.** Postgres refuses NUL in `text` and `jsonb` and lone surrogates in `jsonb`,
  so before the insert `audit.clean_text` (tool, item key, status) and `audit.clean_detail` (the
  `detail` with the call's arguments) drop NUL, replace lone surrogates and non-finite numbers, and cap
  strings (300 characters), lists and objects (20 entries) and nesting (4 levels); a detail still
  longer than `MAX_DETAIL_CHARS` (2000) keeps its plain top-level values and a preview, marked
  `cut: true`. The git service's rows (`gitrepo.access.audit`) use the same sanitiser.
- **Refusals are audited.** An unknown tool (`unknown_tool`, 404), a scope the token lacks
  (`forbidden`, 403) and bad arguments (`invalid`, 422) leave a row with the error code as `status`
  (and the HTTP status in `detail.http`), like every refusal a tool raises.
- **Arguments.** REST (`POST /api/v1/agent/tools/{name}`) and MCP accept the same calls: `call`
  validates the arguments against the tool function's signature with pydantic
  (`tools.validate_args`), from the same parameter list FastMCP builds the MCP schema from
  (`tools.parameters`). Unknown names, missing arguments and values of the wrong type answer
  `invalid` (422); values are coerced as FastMCP's lax mode does (`"5"` for an `int`).

Guard: `test_a_token_call_that_cannot_be_audited_returns_nothing.py`.

## Claim verification

`verify_claim(paper, claim)`: hybrid retrieval within the paper → the LLM judge returns
strict JSON (`supported | partially | refuted | not_found`, evidence sentence ids,
rationale) → code checks that the evidence ids exist and that every number in the claim
appears in the evidence. The call waits up to `VERIFY_WAIT_SECONDS` (60) and otherwise
returns a `job_id` for `verify_status`.

## Questions about a paper

`ask_paper(paper, question)` (scope `read`, `access/ask.py`, decision: ADR 10, amendment of 2026-12-27):
the server's model reads the paper and answers with the items it rests on (`[s:12]`; invented keys are
dropped, `evidence` carries addresses, pages and links, no quotes). For a paper the token may not read
whole, two independent steps keep the text inside:

1. **The request is sorted** by a model call that sees only the request, not the paper: `question`
   (anything one wants to know, summaries of any part included) or `reproduction` (the text itself:
   verbatim, sentence by sentence, translated passage by passage, encoded). In doubt, and when the
   sorting is malformed, it is a question. A reproduction answers `status: refused` with a hint, before
   the paper is read.
2. **The answer is compared with the whole paper** by code (`access/wording.py`), as bare letters and
   digits, so spacing, case and punctuation hide nothing. A shared run of 60 such characters (about ten
   words) is copied; shorter shared runs of 30 or more are when together they make up over half of the
   answer. The title, bibliography entries and display equations may be repeated. Copied passages go back
   to the model once to be reworded; what is still copied is replaced by `[wording withheld]`
   (`wording_withheld` counts them), so a question still gets its answer.

What the second step cannot see is a translation or an encoded copy: only the sorting and the answer
prompt stand against those.

Answers are not excerpts: their audit rows (`ask_paper`, then `ask_paper:answer` with the outcome and
`answer_chars` in `detail`) carry 0 `chars_returned`, the column the budget sums. `ASK_PER_HOUR` (60) per
user protects the model server. Like `verify_claim`, the call waits up to `VERIFY_WAIT_SECONDS` and otherwise
returns a `job_id` (`ask_status`; `access/inline_jobs.py`); an answer about an open paper is not given out
once the paper has become confidential.

### How the paper is read

`access/ask_reading.py` picks one of three ways; the sorting request also says whether a question is about
some places in the paper or about all of it.

| Paper and question | Way |
|---|---|
| up to `ASK_WHOLE_CHARS` (40000) characters | **At once:** the whole text goes into one request. |
| longer, about some places | **Explore:** an agent starts with the abstract, the outline (every section with its size, every figure and table) and the first search hits, then calls `read` (a section with its subsections, a table, a figure, a sentence with its neighbours) and `search` until it can answer. |
| longer, about the paper as a whole | **Survey:** every part (about 20000 characters, cut at section borders, without the bibliography) gets a reader that takes notes; one request merges the notes with the passages they cite. |

- **Limits of exploring:** 10 rounds, 15 calls, 10 minutes, and reading ends when `AGENT_CONTEXT_CHARS` is
  full, so nothing the agent has read is dropped before it answers. At a limit it must answer from what it
  has, and the result says `partial` with a `note`.
- **What was read** is counted by code (`access/ask_document.py`), not claimed by the model:
  `sections_read` were shown to the end, `sections_unread` not or only partly. A survey part whose reader
  failed counts as unread and makes the answer `partial`; when all fail, the question fails.
- A partial analysis without sections is read by page (`page:3`).

Why not always the whole text, or only search hits: an agent that searches and opens passages answered
better than a fixed set of search hits (55.8 % against 48.1 % on average over 12 models,
[SagaScale](https://arxiv.org/abs/2601.09723)), and accuracy peaked at 7 to 10 tool calls and fell above 15
([ACL 2026 industry track](https://aclanthology.org/2026.acl-industry.133/)). For texts that fit, the
studies disagree: the first found the full text better, the second the tools. So `ASK_WHOLE_CHARS` is
provisional until both ways are compared on real papers with the deployed model. A summary needs what no
search asks for, hence the survey; findings on merged notes are mixed
([for](https://arxiv.org/abs/2502.00977), [against](https://arxiv.org/abs/2410.23609)), and the cited
passages go into the merge to keep it close to the text.

Guards: `test_an_agent_may_ask_anything_about_a_confidential_paper_but_never_gets_its_text.py`,
`test_a_long_paper_is_read_section_by_section_and_the_answer_says_what_was_read.py`,
`test_an_answers_copied_wording_is_found_however_it_is_spaced_and_shared_terms_are_not.py`.

## The guide for agents

An agent that has nothing but a token and the app's address must find out how to use the platform
from the app itself: usually no docs site is deployed. So the guide ships with the backend and the
server hands it out:

- **One source**: `backend/src/sqa_papers/agent_guide/guide.md`, package data of `sqa_papers` (hatch
  ships every file below `src/sqa_papers`, and the image's build context is `backend/`), read by
  `sqa_papers.agent_guide`. [MCP and REST](../agents/mcp) includes it with VitePress'
  `@include` instead of copying it. Guard `test_the_agent_guide_has_one_source.py`: the page
  includes the packaged file, no docs page carries its own tool table, `<base>` placeholders stay in
  code. The text is static (no paper data); `<base>` is replaced by `PUBLIC_BASE_URL` when served, so
  agents get this server's URLs.
- **MCP**: the server's `instructions` (sent at initialize; most clients put them into the model's
  context) are a short summary that names the guide. The full text comes from the tool
  `get_agent_guide` (scope `any`, audited like every tool; tools work in every MCP client) and the
  resource `sqa://agent-guide` (for clients that surface resources). Both sit behind the token check
  of `/mcp`.
- **REST**: `GET /api/v1/agent/guide` returns it as `text/plain` (a browser shows it instead of
  downloading `text/markdown`). Gate `api.deps.agent_or_user`: an agent token with any scope, else a
  signed-in session; anonymous callers get 401. Not `public`: the public list stays the sign-in
  routes, and every caller with a reason to read the guide already holds a token or a session.
  `GET /api/v1/agent/tools` and `/ping` name its URL in `guide`.
- **UI**: Project settings → Agent tokens links it next to the freshly shown secret and under
  "Connect an agent" (`agentGuideUrl(appRoot())`, path prefix included); the "Other" snippet fetches
  it with curl. A docs link (`VITE_DOCS_URL`) stays an optional extra.

Guard `test_an_agent_with_only_a_token_finds_the_guide.py`: initialize instructions name the tool,
resource and URL; the resource returns the guide; the route serves tokens of any scope and signed-in
users and refuses anonymous or invalid callers; the tool needs no particular scope.

Client setup: [Connect your agent](../agents/connect), [MCP tools](../agents/mcp).
