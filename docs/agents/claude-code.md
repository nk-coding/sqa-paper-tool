# Claude Code in a VM

The typical setup: Claude Code runs in a VM next to the code project the paper is about, and writes
the paper in this platform — files, literature, citations with evidence, compiling, review — with one
**project token**. Everything a member can do in the editor is possible for it, except what
[Agent parity](../develop/agent-parity) deliberately excludes (members, share links, tokens,
deleting the project, confidential flags, confidential papers whole, the internal chat).

## 1. Token

In the project: **Project settings → Agent tokens → New token** (the button in the panel's header;
role editor or owner). For writing
a paper choose **All permissions** (`read`, `register`, `verify`, `projects:read`, `projects:write`
and `git`). The secret is shown once. **Copy setup for agent** copies everything below with your
values filled in (addresses, project, the `claude mcp add` command, the git clone), but never the
secret: keep the text in a file for Claude Code, put the secret into `SQA_PAPERS_TOKEN`, and let it
set itself up. By hand: put the token into the VM's environment,
together with your user name for git:

```bash
export SQA_PAPERS_TOKEN=sqa_pat_...
export SQA_PAPERS_USER=<your user name>
export SQA_PAPERS_URL=https://<host>
```

The token works only in this project, acts as you with your current role, and every call lands in
the token's call log (project settings).

## 2. MCP server

```bash
claude mcp add --transport http --scope project sqa-papers "$SQA_PAPERS_URL/mcp" \
  --header 'Authorization: Bearer ${SQA_PAPERS_TOKEN}'
```

This writes `.mcp.json` in the code project, which can be checked in (the single quotes keep the
variable, Claude Code expands it from the environment, the secret stays out of the file):

```json
{
  "mcpServers": {
    "sqa-papers": {
      "type": "http",
      "url": "https://<host>/mcp",
      "headers": { "Authorization": "Bearer ${SQA_PAPERS_TOKEN}" }
    }
  }
}
```

Check with `/mcp` in Claude Code: the server lists its tools; `get_project` names the project.
Claude Code passes the server's instructions to the model; they point to the full guide for agents
(`get_agent_guide`, also `$SQA_PAPERS_URL/api/v1/agent/guide`), the text of [MCP and REST](mcp).
The same setup works with Codex, Cursor, OpenCode or Pi; only this step differs, see
[Connect your agent](connect).
Without MCP every tool is also `POST $SQA_PAPERS_URL/api/v1/agent/tools/<name>` with a JSON body.

## 3. Git for bulk work

Clone the paper next to the code without writing the token into `.git/config`:

```bash
git -c credential.helper= -c credential.helper='!f() { echo "username=$SQA_PAPERS_USER"; echo "password=$SQA_PAPERS_TOKEN"; }; f' \
  clone "$SQA_PAPERS_URL/git/<slug>.git" paper
cd paper && git config credential.helper "" && git config --add credential.helper \
  '!f() { echo "username=$SQA_PAPERS_USER"; echo "password=$SQA_PAPERS_TOKEN"; }; f'
```

The empty helper comes first on purpose: it drops the helpers configured before it. Without it, a git login
you saved on the same computer would answer, and the agent would push as you.

`get_project` returns the `git_clone_url`. A push is merged three-way into the live documents, so
co-authors' concurrent edits survive; a non-fast-forward push is rejected (pull first). Every clone
or fetch snapshots the live state first, so git always shows what people see.

## 4. Recommended workflow

| Task | Use |
|---|---|
| Many files, new sections, figures generated from the code, refactorings | git: edit in the clone, commit, push |
| Small edits while people are editing | `read_project_file` → `edit_project_file` (unique `find`) or `write_project_file` with `expected_sha256` |
| Figures from the VM without git | `upload_project_file` (base64, ≤ 25 MB) or multipart `POST /api/projects/{id}/files/upload` |
| Literature | `list_project_papers`, `register_paper` (DOI/arXiv/title), `upload_paper_pdf`, `import_bibtex`, `set_paper_note` |
| What a paper says about something | `ask_paper` with the question (any paper, confidential ones too), then check the passages it names |
| Evidence for a sentence | `search_papers` with the sentence; read around it with `get_passage`, or the whole open paper with `get_paper_text` / `get_paper_pdf` (confidential papers: capped excerpts only) |
| Cite it | `cite_item` (inserts `\cite`, gives the key, links the claim with the item) or `link_evidence` |
| Compile and fix | `compile_project` → `get_project_diagnostics` / `get_project_build_log` → `find_pdf_for_source` / `find_source_for_pdf` → `get_project_pdf` |
| Other versions of the paper | write another root `.tex`, `list_compile_targets`, `compile_project(main_path=…)`, `set_project_main_file` |
| Review | `list_comments`, `get_annotation_origin`, `reply_comment`, `resolve_comment`; `propose_edit` for changes a person should approve; `review_suggestion` |
| Claims | `list_claim_reviews`, `request_claim_check`; fix links with `replace_claim_evidence` — only people mark a claim verified |
| History | `list_history`, `get_history_diff`, `read_file_at_version`, `restore_version`, `create_version` |

A short instruction for the code project's `CLAUDE.md`:

```markdown
The paper lives in the sqa-papers MCP server (one project); read its guide (get_agent_guide) first. Bulk edits go through the git clone in
./paper (pull before, push after); quick edits through edit_project_file with a unique find. Every
factual sentence about related work cites an item found with search_papers (cite_item). Compile
after changes and fix every error get_project_diagnostics reports. Never mark claims verified.
```

## 5. Limits, and why

- **Open papers whole, confidential ones in excerpts**. Papers the project
  holds openly (e.g. public arXiv papers) the agent may read whole: `get_paper_text`,
  `get_paper_pdf`, uncapped excerpts. Papers marked **confidential** (unpublished or under review;
  a PDF uploaded without DOI/arXiv id starts that way, and so does a paper the agent registers or
  imports without uploading its PDF itself) come only as excerpts of at most
  `EXTERNAL_MAX_SENTENCES` (10) sentences / `EXTERNAL_MAX_CHARS` (4000) characters, counted against a
  per-user, per-paper budget of `EXTERNAL_BUDGET_CHARS_PER_PAPER` (20000) characters in 24 h, and
  never as PDF or full text: the platform guarantees they never leave in whole. Questions about them
  always work and cost no budget: `ask_paper` answers from the whole paper in its own words. `sqa-refs.bib` read
  as a file and git clones keep the entry of one whose DOI or arXiv id is confirmed (published
  metadata, so your local build resolves it) and leave out the others; the compiled PDF cites them
  all (deliberately).
- **Uploads**: 120 per user and hour across all tokens; **verification**: `VERIFY_PER_HOUR`;
  **questions**: `ASK_PER_HOUR`; compiles
  below the editor role are rate-limited like in the UI.
- **Owner decisions stay with people** (members, links, tokens, archiving), and only people verify
  claims.
- Everything is audited with the project; your own manuscript text is not charged against any budget.

The full tool list with arguments: [MCP and REST](mcp) (kept complete by a guard test), or
`GET $SQA_PAPERS_URL/api/v1/agent/tools`.
