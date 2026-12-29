# Agent tokens and MCP

External agents authenticate with an **agent token**. A token belongs to **one project**: it
acts as you, but only inside that project. It sees the project's papers (the ones marked
confidential there only as capped excerpts), its files and claims, and nothing else — not your
other projects, not papers other projects hold.

**Create a token** in the project: **Project settings → Agent tokens** (role editor or owner):
name, scopes and expiry.

| Scope | Allows |
|---|---|
| `read` | find the project's papers, overviews, list and fetch figures/tables/equations/references, search, passages |
| `register` | add a paper to the project by identifier (without a PDF it shows as *missing PDF* in [Literature](./related-work)) |
| `verify` | check a claim against one of the project's papers |
| `projects:read` | the manuscript: read files, compile, diagnostics, claims |
| `projects:write` | edit the manuscript's files directly, attach claim evidence |
| `git` | clone and push the project's repository ([Sharing](./writing-sharing)) |

The secret is shown **once**; copy it into your agent's configuration. Revoke a token at any
time in the project settings (your own; the project owner can revoke any token of the project);
its call log shows every request with paper, item and size, refused ones too. A request that
cannot be logged gets no answer. A token stops working when you
leave the project. For another project, create a token there.

**Settings → Agent tokens** (global settings) lists all your tokens across projects, read-only.
Tokens created before projects owned everything (user-wide tokens without a project) were
revoked by the migration and are rejected; create a new one in the project.

To use git yourself you need none of these: sign in as described in
[Sharing → Sign in to git](./writing-sharing#sign-in-to-git).

**Limits.** Papers the project holds openly (e.g. public arXiv papers) the agent may read whole,
PDF included. Papers marked **confidential** in the project it reaches only in capped answers
(about ten sentences or one subsection), counted against a 24-hour budget per user (summed over all
their tokens) and paper, and over all time at most a quarter of the paper's text (captions, tables,
check rationales and the text of claim evidence included); the project owner can reset that per member and paper under Project
settings → Agent tokens. Never as a PDF. **Questions always work**: the agent may ask anything about a
confidential paper, summaries included, also when its excerpts are used up. The platform's own model
reads the paper and answers in its own words; only requests for the text itself are refused. So an agent
can learn what a confidential paper says, but not get its text. An uploaded PDF without DOI or arXiv id starts
confidential; only members change the flag. Everything else about a confidential paper (title,
metadata, BibTeX entry, the claims citing it) the agent sees like any other. Every call is in the
token's call log.

**Connect an agent** (Claude Code, Codex, Cursor, OpenCode, Pi or any other MCP client): the
server speaks MCP over Streamable HTTP at `/mcp` with `Authorization: Bearer <token>`. Below the
token list, **Connect an agent** shows the config for your client with this server's address and
the token read from `SQA_PAPERS_TOKEN`. Step-by-step: [Connect your agent](../agents/connect) and
[MCP tools](../agents/mcp).

**The guide for agents comes from the app.** The agent needs no docs site: the server tells it at
connect where its guide is (scopes, rules, every tool), and serves it as the MCP tool
`get_agent_guide` and at `/api/v1/agent/guide` (below the app's address) to any of the project's
tokens. The token settings show that address next to a new token and under **Connect an agent**;
hand it to your agent if its client ignores what the server says at connect
([how the agent finds it](../agents/connect#guide)).
