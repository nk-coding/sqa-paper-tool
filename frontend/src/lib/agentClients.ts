/**
 * How each agent client connects to this server's MCP endpoint, in one place: the project
 * settings' "Connect an agent" switch (TokensPanel) shows these snippets, and docs/agents/connect.md
 * carries the same ones for `https://<host>` (guard: agentClientSnippetsReadTheTokenFromTheEnvironment.test.ts).
 * The "Other" snippet and the token settings also name the guide the app serves to agents ({@link agentGuideUrl}).
 *
 * Every snippet reads the token from the environment variable `SQA_PAPERS_TOKEN`; none ever holds
 * a secret. Formats as documented by each client (checked 2026-12-12; sources in connect.md).
 */

export const TOKEN_ENV = "SQA_PAPERS_TOKEN";
export const SERVER_NAME = "sqa-papers";

export type AgentClientId = "claude-code" | "codex" | "cursor" | "opencode" | "pi" | "other";

export interface AgentClient {
    id: AgentClientId;
    /** Product name; not translated. */
    label: string;
    /** Where the config goes: a file in the project and/or one for all projects (paths only). */
    files: { project?: string; user?: string };
    /** The config file's content for the server at `base` (origin, no trailing slash needed). */
    config: (base: string) => string;
    /** A one-line CLI command that writes the same entry, where the client has one. */
    command?: (base: string) => string;
}

/** The MCP endpoint (Streamable HTTP) of the server at `base`. */
export function mcpUrl(base: string): string {
    return `${base.replace(/\/+$/, "")}/mcp`;
}

/** The REST mirror of the agent tools at `base`. */
export function agentApiUrl(base: string): string {
    return `${base.replace(/\/+$/, "")}/api/v1/agent`;
}

/**
 * The guide for agents the server itself serves (Markdown; any agent token or a signed-in user):
 * how to use the platform, every tool, the rules. Pass `appRoot()` as `base`, so it keeps the path prefix.
 */
export function agentGuideUrl(base: string): string {
    return `${agentApiUrl(base)}/guide`;
}

const json = (value: unknown) => JSON.stringify(value, null, 2);
const bearer = (ref: string) => ({ Authorization: `Bearer ${ref}` });

function otherConfig(base: string): string {
    const api = agentApiUrl(base);
    const auth = `-H "Authorization: Bearer $${TOKEN_ENV}"`;
    return [
        `# MCP (Streamable HTTP)`,
        `URL:    ${mcpUrl(base)}`,
        `Header: Authorization: Bearer <value of $${TOKEN_ENV}>`,
        ``,
        `# The guide for agents (Markdown): scopes, rules, every tool`,
        `curl -s ${auth} ${agentGuideUrl(base)}`,
        ``,
        `# REST mirror: the same tools, JSON in and out`,
        `curl -s ${auth} ${api}/tools`,
        `curl -s ${auth} -H 'Content-Type: application/json' -d '{}' \\`,
        `  ${api}/tools/get_project`,
    ].join("\n");
}

export const AGENT_CLIENTS: readonly AgentClient[] = [
    {
        id: "claude-code",
        label: "Claude Code",
        files: { project: ".mcp.json" },
        config: (base) => json({ mcpServers: { [SERVER_NAME]: { type: "http", url: mcpUrl(base), headers: bearer(`\${${TOKEN_ENV}}`) } } }),
        command: (base) =>
            `claude mcp add --transport http --scope project ${SERVER_NAME} ${mcpUrl(base)} \\\n  --header 'Authorization: Bearer \${${TOKEN_ENV}}'`,
    },
    {
        id: "codex",
        label: "Codex",
        files: { project: ".codex/config.toml", user: "~/.codex/config.toml" },
        config: (base) => `[mcp_servers.${SERVER_NAME}]\nurl = "${mcpUrl(base)}"\nbearer_token_env_var = "${TOKEN_ENV}"`,
        command: (base) => `codex mcp add ${SERVER_NAME} --url ${mcpUrl(base)} --bearer-token-env-var ${TOKEN_ENV}`,
    },
    {
        id: "cursor",
        label: "Cursor",
        files: { project: ".cursor/mcp.json", user: "~/.cursor/mcp.json" },
        config: (base) => json({ mcpServers: { [SERVER_NAME]: { url: mcpUrl(base), headers: bearer(`\${env:${TOKEN_ENV}}`) } } }),
    },
    {
        id: "opencode",
        label: "OpenCode",
        files: { project: "opencode.json", user: "~/.config/opencode/opencode.json" },
        config: (base) =>
            json({
                $schema: "https://opencode.ai/config.json",
                mcp: { servers: { [SERVER_NAME]: { type: "remote", url: mcpUrl(base), headers: bearer(`{env:${TOKEN_ENV}}`), oauth: false } } },
            }),
        command: (base) => `opencode mcp add ${SERVER_NAME} --url ${mcpUrl(base)} \\\n  --header 'Authorization=Bearer {env:${TOKEN_ENV}}'`,
    },
    {
        id: "pi",
        label: "Pi",
        files: { project: ".pi/mcp.json", user: "~/.pi/agent/mcp.json" },
        config: (base) =>
            json({ mcpServers: { [SERVER_NAME]: { url: mcpUrl(base), headers: bearer(`\${${TOKEN_ENV}}`), exposure: "direct" } } }),
        command: (base) => `pi mcp add ${SERVER_NAME} --url ${mcpUrl(base)} --bearer-token-env-var ${TOKEN_ENV}`,
    },
    { id: "other", label: "Other", files: {}, config: otherConfig },
];

export const DEFAULT_AGENT_CLIENT: AgentClientId = "claude-code";

export function isAgentClientId(value: unknown): value is AgentClientId {
    return AGENT_CLIENTS.some((c) => c.id === value);
}

export function agentClient(id: AgentClientId): AgentClient {
    return AGENT_CLIENTS.find((c) => c.id === id) ?? AGENT_CLIENTS[0]!;
}

/** The setup guide section of a client; `docsBase` is the docs site root (empty: no hosted docs). */
export function agentClientDocsUrl(docsBase: string, id: AgentClientId): string {
    return `${docsBase.replace(/\/+$/, "")}/agents/connect#${id}`;
}
