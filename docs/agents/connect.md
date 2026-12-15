# Connect your agent

Any coding agent that speaks MCP over Streamable HTTP can work with a project: Claude Code, Codex,
Cursor, OpenCode, Pi and others. The server is at `<base>/mcp` (`<base>` = the address you open the
app at) and expects the header `Authorization: Bearer <project token>`. Scripts and agents without
MCP use the [REST mirror](mcp#rest-mirror) with the same tools.

**Project settings → Agent tokens → Connect an agent** shows the snippets below with your server's
address filled in and remembers the client you chose last.

## 1. Token

In the project: **Project settings → Agent tokens**, which lists the project's tokens first; **New
token** in its header opens the form above the list (role editor or owner). Pick the
permissions with a preset — **Read only**, **Read and edit** (the default: everything but git) or
**All permissions** (for an agent that writes the paper: `read`, `register`, `verify`,
`projects:read`, `projects:write` and `git`) — or tick scopes one by one; each row says what it
unlocks ([table](mcp#token)). Over the API, `"scopes": ["all"]` asks for every scope. The secret is
shown once, at the top of the panel; put it into the agent's environment.

**Copy setup for agent** (next to the secret, and as an icon on every active token) copies one
self-contained text for the agent, which you can keep in a file: the app, MCP (Streamable HTTP) and
REST addresses, the guide's URL, the project, the token as a placeholder `sqa_pat_<prefix>_<SECRET>`
(the text never contains the secret; the agent reads it from `SQA_PAPERS_TOKEN`), what each granted
scope allows, the Claude Code command and `.mcp.json` entry below, and
the git clone when the token has `git`. Or set things up by hand: put the token into the
environment the agent starts from, never into a config file:

```bash
export SQA_PAPERS_TOKEN=sqa_pat_...
```

Every snippet on this page reads the token from `SQA_PAPERS_TOKEN`, so the config files can be
checked in. The token sees only its project; for another project create a token there. Check
`Project settings → Agent tokens → Calls` for what the agent read.

## 2. Your client

### Claude Code {#claude-code}

`.mcp.json` in your working directory (Claude Code expands `${VAR}` in `url` and `headers`):

```json
{
  "mcpServers": {
    "sqa-papers": {
      "type": "http",
      "url": "https://<host>/mcp",
      "headers": {
        "Authorization": "Bearer ${SQA_PAPERS_TOKEN}"
      }
    }
  }
}
```

or the same entry with one command (single quotes keep the variable unexpanded, so the secret stays
out of the file):

```bash
claude mcp add --transport http --scope project sqa-papers https://<host>/mcp \
  --header 'Authorization: Bearer ${SQA_PAPERS_TOKEN}'
```

Check with `/mcp`: the server lists its tools; `get_project` names the project. For the full
setup in a VM next to your code (git clone, writing workflow, a `CLAUDE.md` snippet) see
[Claude Code in a VM](claude-code).

### Codex {#codex}

`~/.codex/config.toml` (or `.codex/config.toml` in a trusted project). Codex reads the bearer
token from the variable named in `bearer_token_env_var`:

```toml
[mcp_servers.sqa-papers]
url = "https://<host>/mcp"
bearer_token_env_var = "SQA_PAPERS_TOKEN"
```

or:

```bash
codex mcp add sqa-papers --url https://<host>/mcp --bearer-token-env-var SQA_PAPERS_TOKEN
```

`codex mcp list` shows the server; `/mcp` inside Codex lists its tools.

### Cursor {#cursor}

`.cursor/mcp.json` in your working directory, or `~/.cursor/mcp.json` for all of them. Cursor
interpolates `${env:NAME}` in `url` and `headers`:

```json
{
  "mcpServers": {
    "sqa-papers": {
      "url": "https://<host>/mcp",
      "headers": {
        "Authorization": "Bearer ${env:SQA_PAPERS_TOKEN}"
      }
    }
  }
}
```

Cursor resolves the variable from the environment it was started in: launched from the desktop it
may not see a variable exported in a terminal, so start it from that terminal (`cursor .`) or set
the variable for your session. Over Remote-SSH the variable is read on your local machine. The
server shows up under Settings → MCP with its tools.

### OpenCode {#opencode}

`opencode.json` in your working directory, or `~/.config/opencode/opencode.json`. OpenCode
substitutes `{env:NAME}` (no `$`); `oauth: false` keeps it from trying an OAuth sign-in:

```json
{
  "$schema": "https://opencode.ai/config.json",
  "mcp": {
    "servers": {
      "sqa-papers": {
        "type": "remote",
        "url": "https://<host>/mcp",
        "headers": {
          "Authorization": "Bearer {env:SQA_PAPERS_TOKEN}"
        },
        "oauth": false
      }
    }
  }
}
```

or (add `--global` for every project):

```bash
opencode mcp add sqa-papers --url https://<host>/mcp \
  --header 'Authorization=Bearer {env:SQA_PAPERS_TOKEN}'
```

`opencode mcp list` shows the connection. Releases before the V2 configuration put the server
directly under `mcp` (`"mcp": { "sqa-papers": { "type": "remote", … } }`) instead of under
`mcp.servers`.

### Pi {#pi}

`~/.pi/agent/mcp.json` (all projects) or `.pi/mcp.json` (one project, read after you trust it):

```json
{
  "mcpServers": {
    "sqa-papers": {
      "url": "https://<host>/mcp",
      "headers": {
        "Authorization": "Bearer ${SQA_PAPERS_TOKEN}"
      },
      "exposure": "direct"
    }
  }
}
```

or:

```bash
pi mcp add sqa-papers --url https://<host>/mcp --bearer-token-env-var SQA_PAPERS_TOKEN
```

The command keeps Pi's default exposure (code mode); `exposure: "direct"` shows the tools to the
model as ordinary tools. Run `/reload` in a running Pi after editing the file. With a local model,
see [Pi](pi).

### Other clients {#other}

Any client with Streamable HTTP and custom headers needs only:

```text
# MCP (Streamable HTTP)
URL:    https://<host>/mcp
Header: Authorization: Bearer <value of $SQA_PAPERS_TOKEN>

# The guide for agents (Markdown): scopes, rules, every tool
curl -s -H "Authorization: Bearer $SQA_PAPERS_TOKEN" https://<host>/api/v1/agent/guide

# REST mirror: the same tools, JSON in and out
curl -s -H "Authorization: Bearer $SQA_PAPERS_TOKEN" https://<host>/api/v1/agent/tools
curl -s -H "Authorization: Bearer $SQA_PAPERS_TOKEN" -H 'Content-Type: application/json' -d '{}' \
  https://<host>/api/v1/agent/tools/get_project
```

A client that starts only local (stdio) servers can reach it through the
[mcp-remote](https://github.com/geelen/mcp-remote) bridge:

```json
{
  "mcpServers": {
    "sqa-papers": {
      "command": "npx",
      "args": ["-y", "mcp-remote", "https://<host>/mcp", "--header", "Authorization:${AUTH_HEADER}"],
      "env": { "AUTH_HEADER": "Bearer ${SQA_PAPERS_TOKEN}" }
    }
  }
}
```

(No spaces around `:` in the argument: some clients pass arguments with spaces to `npx` mangled.
Whether `${SQA_PAPERS_TOKEN}` is expanded in `env` depends on the client; where it is not, start the
client with `AUTH_HEADER` exported.) Tool list and arguments: [MCP and REST](mcp).

## 3. How the agent finds the guide {#guide}

The app serves its own guide for agents — token scopes, the rules for confidential papers, every
tool with its arguments, the usual workflows — so an agent with nothing but the token and the
app's address can learn the platform without a docs site. It is the text of
[MCP and REST](mcp), shipped with the server:

- **Over MCP** the server's instructions, which the client receives when it connects, summarise the
  guide and point to it; the full text is the tool `get_agent_guide` (any token may call it) and the
  resource `sqa://agent-guide`.
- **Over REST** `GET https://<host>/api/v1/agent/guide` with the token returns it as Markdown;
  `GET …/api/v1/agent/tools` and `…/ping` name that address in `guide`. A signed-in person can open
  the same address in the browser.
- **In the app** Project settings → Agent tokens shows the address (with the app's path prefix)
  next to a freshly created token and under **Connect an agent**; copy it into the agent's prompt
  if the client ignores server instructions.

A first prompt that works with any client: *"Read the guide of the sqa-papers server
(`get_agent_guide`) before you start."*

## Sources

The formats follow each client's own documentation as of 2026-12-12:
[Claude Code](https://code.claude.com/docs/en/mcp),
[Codex](https://developers.openai.com/codex/mcp) (and `codex mcp add --help`),
[Cursor](https://cursor.com/docs/context/mcp),
[OpenCode](https://opencode.ai/docs/mcp-servers/),
[Pi](https://pi.dev/docs/latest/mcp),
[mcp-remote](https://github.com/geelen/mcp-remote). The snippets live in
`frontend/src/lib/agentClients.ts`; a test keeps this page and the app in step.
