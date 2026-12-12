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

| Tool | Scope |
|---|---|
| `find_paper`, `paper_status`, `paper_overview` | read |
| `list_figures`, `list_tables`, `list_equations`, `list_references`, `get_reference` | read |
| `get_figure` (PNG image), `get_table` (cells + optional image) | read |
| `search_paper`, `search_papers` (across the project), `get_passage`, `find_statement` | read |
| `register_paper` (adds a project paper; without PDF until one is uploaded) | register |
| `verify_claim`, `verify_status` | verify |
| `get_project`, `list_project_files`, `read_project_file`, `compile_project`, `get_project_build`, `get_project_diagnostics`, `get_project_build_log`, `get_project_pdf`, `list_compile_targets`, `get_project_word_count`, `list_project_claims`, `get_paper_bibtex` | projects:read |
| `write_project_file`, `edit_project_file`, `set_project_main_file`, `add_claim_evidence`, `cite_item`, `set_paper_bibtex`, `reset_paper_bibtex` | projects:write |

Every result carries item addresses and a deep link for a person to check.

## Exposure limits

Decision 2026-12-11 (docs/PLAN.md §10): a token may get a paper its project holds
**non-confidentially** whole; it must never be able to reassemble a **confidential** one.
`access.visibility.whole_paper_allowed(conn, viewer, paper_id)` decides (internal viewers: always;
tokens: non-confidential project papers; share-link guests: never), `access.budget.caps_for` and
`remaining_chars` follow it.

- **Non-confidential project papers**: `get_paper_text` (all items in reading order, paginated),
  `get_paper_pdf` / `GET /api/v1/agent/paper.pdf`, and uncapped excerpt tools; no budget. Calls
  are audited with their characters.
- **Confidential project papers**, per response: at most `EXTERNAL_MAX_SENTENCES` (10) sentences
  and `EXTERNAL_MAX_CHARS` (4000) characters of paper text; per user (all their tokens) and paper:
  `EXTERNAL_BUDGET_CHARS_PER_PAPER` (20000) characters in 24 h, computed from `audit_log`. Figures,
  tables, metadata and verdicts count only their text. No PDF, no full text (`confidential`, 403).
- Papers of other projects do not exist for tokens (`not_found`), even when another project holds
  the same paper openly. Share-link guests never see confidential papers
  (`visibility.hides_confidential`).
- The compiled manuscript PDF and its log may contain confidential bibliography entries; that is
  deliberate (the manuscript is the project's own output). Git clones, zip downloads and
  `sqa-refs.bib` read as a file stay the external view without them.
- New uploads: `project_papers.starts_confidential` — a PDF without a public identifier (DOI,
  arXiv id) starts confidential; papers added by identifier start open. Tokens never flip the flag.
- Every call writes an `audit_log` row with its `project_id`, visible to the token owner (the
  token's call log in the project settings) and administrators.

## Claim verification

`verify_claim(paper, claim)`: hybrid retrieval within the paper → the LLM judge returns
strict JSON (`supported | partially | refuted | not_found`, evidence sentence ids,
rationale) → code checks that the evidence ids exist and that every number in the claim
appears in the evidence. The call waits up to `VERIFY_WAIT_SECONDS` (60) and otherwise
returns a `job_id` for `verify_status`.

Client setup: [Connect your agent](../agents/connect), [MCP tools](../agents/mcp).
