import { describe, expect, it } from "vitest";
import { agentSetupText, type AgentSetupInput } from "./agentSetup";
import { agentGuideUrl, mcpUrl } from "./agentClients";
import { SCOPE_FOR_AGENTS, TOKEN_SCOPES } from "./tokenScopes";

const BASE = "https://papers.example.org/paper";
const TOKEN = "sqa_pat_abcdefABCDEF_secretsecretsecretsecret";
const input = (over: Partial<AgentSetupInput> = {}): AgentSetupInput => ({
    base: `${BASE}/`,
    project: { id: "p-123", title: "My survey", slug: "my-survey" },
    scopes: [...TOKEN_SCOPES],
    prefix: "abcdefABCDEF",
    username: "alice",
    ...over,
});

describe("the agent setup text carries everything an agent needs", () => {
    it("names the token, the MCP endpoint with its transport, REST, the guide and the project", () => {
        const text = agentSetupText(input());
        expect(text).toContain("export SQA_PAPERS_TOKEN='sqa_pat_abcdefABCDEF_<SECRET>'");
        expect(text).toContain(mcpUrl(BASE));
        expect(text).toContain("Streamable HTTP");
        expect(text).toContain(`${BASE}/api/v1/agent`);
        expect(text).toContain(agentGuideUrl(BASE));
        expect(text).toContain("My survey");
        expect(text).toContain("p-123");
    });

    it("explains every granted scope and lists the missing ones", () => {
        const text = agentSetupText(input({ scopes: ["projects:read", "read"] }));
        expect(text).toContain(`- read: ${SCOPE_FOR_AGENTS.read}`);
        expect(text).toContain(`- projects:read: ${SCOPE_FOR_AGENTS["projects:read"]}`);
        expect(text).not.toContain(`- git: `);
        expect(text).toContain("Not granted: register, verify, projects:write, git");
    });

    it("carries ready-to-paste Claude Code and mcpServers snippets", () => {
        const text = agentSetupText(input());
        expect(text).toContain(`claude mcp add --transport http --scope project sqa-papers ${mcpUrl(BASE)}`);
        const json = text.split("```json\n")[1]!.split("\n```")[0]!;
        expect(JSON.parse(json).mcpServers["sqa-papers"].url).toBe(mcpUrl(BASE));
    });

    it("adds the git clone with user name and credential helper only with the git scope", () => {
        const withGit = agentSetupText(input({ cloneUrl: "https://git.example.org/git/my-survey.git" }));
        expect(withGit).toContain("clone https://git.example.org/git/my-survey.git paper");
        expect(withGit).toContain("export SQA_PAPERS_USER=alice");
        expect(agentSetupText(input())).toContain(`clone ${BASE}/git/my-survey.git paper`);
        const noGit = agentSetupText(input({ scopes: ["read"] }));
        expect(noGit).not.toContain("my-survey.git");
        expect(noGit).not.toContain("credential.helper");
    });

    it("never carries the secret, so the text can be kept in a file", () => {
        const text = agentSetupText(input());
        expect(text).not.toContain(TOKEN);
        expect(text).not.toContain("secretsecret");
        expect(text).toContain("export SQA_PAPERS_TOKEN='sqa_pat_abcdefABCDEF_<SECRET>'");
        expect(text).toContain("never in a file");
    });
});
