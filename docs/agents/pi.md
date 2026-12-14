# Using the SQA Paper Tool from Pi

[Pi](https://github.com/earendil-works/pi) (`@earendil-works/pi-coding-agent`) has built-in
MCP support (stdio and Streamable HTTP). Combined with a local model it reviews papers
without the paper ever leaving the institute: Pi asks for outlines, figures, passages and
verdicts, never for the PDF.

## 1. Token

Open the project Pi should work in → Project settings → Agent tokens → create one. For reviewing,
**Read only** (`read`, `verify`, `projects:read`) is enough; **Read and edit** adds managing the
literature (`register`) and changing the manuscript (`projects:write`). The token sees only this
project's papers and files. Put it in your shell environment:

```bash
export SQA_PAPERS_TOKEN=sqa_pat_...
```

## 2. MCP server

`~/.pi/agent/mcp.json` (all projects) or `.pi/mcp.json` (one project):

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

or `pi mcp add sqa-papers --url https://<host>/mcp --bearer-token-env-var SQA_PAPERS_TOKEN`
(then set the exposure with `/mcp`). In a running Pi, `/reload` picks up the file.

`exposure: "direct"` shows the tools to the model as ordinary tools instead of Pi's
default code mode, which keeps the small toolset visible and the calls auditable. The same
connection for other clients: [Connect your agent](connect).

## 3. Model

Point Pi at the institute endpoint in `~/.pi/agent/models.json` (`"api":
"openai-completions"`, `baseUrl` of the llm-proxy, model `qwen-38-27B`), so the reasoning
also stays local.

## 4. Working pattern

Prompt Pi along these lines: *"Use sqa-papers. For each claim in my related-work section,
find the paper among the project's papers, verify the claim with verify_claim and list the
verdicts with their links."* One token per project: for another project, create a token there.
The server's MCP instructions already describe the workflow (overview → lists → pieces →
verify) and the caps, and point to the full guide (`get_agent_guide`, see
[how the agent finds it](connect#guide)). Check `Project settings → Agent tokens → calls` to see exactly what Pi read.
