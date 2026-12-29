/**
 * "Copy setup for agent" (TokensPanel): one self-contained text an agent can set itself up from —
 * addresses (app, MCP, REST, the guide), the project, the token as a placeholder naming its prefix
 * (never the secret: people keep this text in a file, the secret goes only into the environment),
 * what the granted scopes allow, ready-to-paste Claude Code
 * and `mcpServers` snippets, and the git clone when the token has `git`. English, like the guide the
 * agent reads next. Connection details as in docs/agents/connect.md and claude-code.md; the
 * snippets are the ones of lib/agentClients.ts (they read the token from `SQA_PAPERS_TOKEN`).
 * Guard: agentSetupTextCarriesEverythingAnAgentNeeds.test.ts.
 */
import type { TokenScope } from "@/types";
import { TOKEN_ENV, agentApiUrl, agentClient, agentGuideUrl, mcpUrl } from "./agentClients";
import { SCOPE_FOR_AGENTS, TOKEN_SCOPES, sortScopes } from "./tokenScopes";

export const USER_ENV = "SQA_PAPERS_USER";
export const URL_ENV = "SQA_PAPERS_URL";

export interface AgentSetupInput {
    /** The app's root (origin + path prefix), e.g. `appRoot()`. */
    base: string;
    project: { id: string; title: string; slug: string };
    scopes: readonly TokenScope[];
    /** The token's prefix, for the placeholder (the secret itself never enters the text). */
    prefix: string;
    /** The token user's login: git's user name. */
    username: string;
    /** The server's clone URL (GET /api/projects/{id}/git); default `<base>/git/<slug>.git`. */
    cloneUrl?: string | null;
}

/** The token as it goes into the export line: a placeholder with the token's prefix. */
export function tokenValue(input: Pick<AgentSetupInput, "prefix">): string {
    return `sqa_pat_${input.prefix}_<SECRET>`;
}

function header(i: AgentSetupInput): string[] {
    const base = i.base.replace(/\/+$/, "");
    return [
        `# Set up access to the SQA Paper Tool project "${i.project.title}"`,
        "",
        "You work in ONE project of the SQA Paper Tool (papers analysed into citable items, a LaTeX",
        "manuscript, claims linked to evidence) through MCP or REST with a project token. The token",
        `acts as the user "${i.username}" with their role in this project and sees nothing else.`,
        "",
        "## Addresses",
        `- App: ${base}`,
        `- MCP endpoint: ${mcpUrl(base)} (transport: Streamable HTTP, stateless; header Authorization: Bearer <token>)`,
        `- REST mirror: ${agentApiUrl(base)} (POST /tools/<name> with a JSON object; GET /tools lists every tool)`,
        `- Guide for agents, read it first: ${agentGuideUrl(base)} (Markdown, same Bearer header; MCP tool get_agent_guide)`,
        `- Project: "${i.project.title}" (id ${i.project.id}, slug ${i.project.slug}); no tool takes a project argument`,
    ];
}

function tokenSection(i: AgentSetupInput): string[] {
    const lines = ["", "## Token", "The token is not in this text. It lives only in the environment, never in a file:", "",
        "```bash",
        `export ${TOKEN_ENV}='${tokenValue(i)}'`, `export ${URL_ENV}=${i.base.replace(/\/+$/, "")}`];
    if (i.scopes.includes("git")) lines.push(`export ${USER_ENV}=${i.username}`);
    lines.push("```");
    lines.push("", `<SECRET>: the user sets ${TOKEN_ENV} to the full token (shown to them once, at creation); if it is unset, ask them.`);
    return lines;
}

function scopeSection(scopes: readonly TokenScope[]): string[] {
    const granted = sortScopes(scopes);
    const missing = TOKEN_SCOPES.filter((s) => !granted.includes(s));
    const lines = ["", "## Granted scopes", ...granted.map((s) => `- ${s}: ${SCOPE_FOR_AGENTS[s]}`)];
    if (missing.length) lines.push(`Not granted: ${missing.join(", ")} (their tools answer forbidden, HTTP 403).`);
    return lines;
}

function clientSection(base: string): string[] {
    const claude = agentClient("claude-code");
    return [
        "",
        "## Connect: Claude Code",
        "```bash",
        claude.command!(base),
        "```",
        "",
        "## Connect: any MCP client with an mcpServers file (.mcp.json and the like)",
        "```json",
        claude.config(base),
        "```",
        "",
        "Check the connection (answers with the user and the scopes):",
        "```bash",
        `curl -s -H "Authorization: Bearer $${TOKEN_ENV}" ${agentApiUrl(base)}/ping`,
        "```",
    ];
}

function gitSection(i: AgentSetupInput): string[] {
    if (!i.scopes.includes("git")) return [];
    const url = i.cloneUrl || `${i.base.replace(/\/+$/, "")}/git/${i.project.slug}.git`;
    const helper = `'!f() { echo "username=$${USER_ENV}"; echo "password=$${TOKEN_ENV}"; }; f'`;
    return [
        "",
        "## Git (bulk work)",
        "Clone without writing the token into .git/config (user name + token as password):",
        "```bash",
        // The empty helper drops the ones configured before it: a person's saved git login must not answer for the agent.
        `git -c credential.helper= -c credential.helper=${helper} \\`,
        `  clone ${url} paper`,
        `cd paper && git config credential.helper "" && git config --add credential.helper ${helper}`,
        "```",
        "A push is merged three-way into the live text; pull before, push after.",
    ];
}

const NEXT_STEPS = [
    "",
    "## First steps",
    "1. Read the guide (get_agent_guide or the guide URL above): rules, every tool and its arguments.",
    "2. get_project (projects:read) names the project, your role, whether it has a manuscript and its git clone URL.",
    "3. Cite every claim by the item `address` the tools return and give the user the `link`.",
];

/** The whole setup text (Markdown). */
export function agentSetupText(input: AgentSetupInput): string {
    const base = input.base.replace(/\/+$/, "");
    return [...header(input), ...tokenSection(input), ...scopeSection(input.scopes), ...clientSection(base),
        ...gitSection(input), ...NEXT_STEPS].join("\n");
}
