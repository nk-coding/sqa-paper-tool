import { describe, expect, it } from "vitest";
import connectDe from "../../../docs/de/agents/connect.md?raw";
import connectEn from "../../../docs/agents/connect.md?raw";
import { AGENT_CLIENTS, DEFAULT_AGENT_CLIENT, TOKEN_ENV, agentClientDocsUrl, mcpUrl } from "./agentClients";

const BASE = "https://papers.example.org";
const DOCS_HOST = "https://<host>";

function snippets(base: string): [string, string][] {
    return AGENT_CLIENTS.flatMap((c) => [[c.id, c.config(base)], ...(c.command ? [[c.id, c.command(base)] as [string, string]] : [])]);
}

describe("agent client snippets read the token from the environment", () => {
    it("offers Claude Code, Codex, Cursor, OpenCode, Pi and a generic entry, Claude Code first", () => {
        expect(AGENT_CLIENTS.map((c) => c.id)).toEqual(["claude-code", "codex", "cursor", "opencode", "pi", "other"]);
        expect(DEFAULT_AGENT_CLIENT).toBe("claude-code");
    });

    it("points every snippet at the server's /mcp and names SQA_PAPERS_TOKEN", () => {
        expect(TOKEN_ENV).toBe("SQA_PAPERS_TOKEN");
        for (const [id, text] of snippets(BASE)) {
            expect(text, id).toContain(mcpUrl(BASE));
            expect(text, id).toContain(TOKEN_ENV);
        }
        expect(mcpUrl(`${BASE}/`)).toBe(`${BASE}/mcp`);
    });

    it("never puts a literal token or the old variable name into a snippet", () => {
        for (const [id, text] of snippets(BASE)) {
            expect(text, id).not.toMatch(/sqa_pat_/);
            expect(text, id).not.toMatch(/(?<!SQA_)PAPERS_TOKEN/);
        }
    });

    it("writes the JSON configs as valid JSON", () => {
        for (const c of AGENT_CLIENTS.filter((x) => x.config(BASE).startsWith("{"))) {
            expect(() => JSON.parse(c.config(BASE)), c.id).not.toThrow();
        }
    });

    it("keeps the docs page in both languages in step: a section per client with the same snippets", () => {
        for (const page of [connectEn, connectDe]) {
            for (const c of AGENT_CLIENTS) expect(page).toContain(`{#${c.id}}`);
            for (const [id, text] of snippets(DOCS_HOST)) expect(page, id).toContain(text);
        }
    });

    it("links each client to its section of the guide in the user's language", () => {
        expect(agentClientDocsUrl("https://docs.example.org/", "codex", "en")).toBe("https://docs.example.org/agents/connect#codex");
        expect(agentClientDocsUrl("https://docs.example.org", "pi", "de")).toBe("https://docs.example.org/de/agents/connect#pi");
    });
});
