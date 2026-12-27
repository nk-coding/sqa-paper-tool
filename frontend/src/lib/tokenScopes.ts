/**
 * The scopes of a project's agent tokens (backend `auth.models.SCOPES`) and the presets the token
 * form offers (TokensPanel). What each scope unlocks is written once for people (i18n
 * `settings.tokens.scope` / `scopeHint`) and once for agents ({@link SCOPE_FOR_AGENTS}, part of the
 * copied setup, lib/agentSetup.ts); docs/agents/mcp.md has the full table.
 *
 * `projects:write` alone already opens the project's REST routes for reading, but the read tools ask
 * for `projects:read`, so the form keeps the two together: write brings read along, dropping read
 * drops write.
 */
import type { TokenScope } from "@/types";

export const TOKEN_SCOPES: readonly TokenScope[] = ["read", "register", "verify", "projects:read", "projects:write", "git"];

export type ScopePreset = "readOnly" | "readWrite" | "all";
export const SCOPE_PRESET_IDS: readonly ScopePreset[] = ["readOnly", "readWrite", "all"];

export const SCOPE_PRESETS: Record<ScopePreset, readonly TokenScope[]> = {
    /** Reads papers and the project, runs the claim checker; changes nothing. */
    readOnly: ["read", "verify", "projects:read"],
    /** Everything through MCP/REST, with the user's role in the project; no git. */
    readWrite: ["read", "register", "verify", "projects:read", "projects:write"],
    all: TOKEN_SCOPES,
};

/** The form starts here; "All permissions" is one click to its right. */
export const DEFAULT_SCOPE_PRESET: ScopePreset = "readWrite";

/** Scopes in the backend's order, without duplicates. */
export function sortScopes(scopes: Iterable<TokenScope>): TokenScope[] {
    const set = new Set(scopes);
    return TOKEN_SCOPES.filter((s) => set.has(s));
}

/** The preset these scopes are exactly, else "custom". */
export function presetOf(scopes: readonly TokenScope[]): ScopePreset | "custom" {
    const key = sortScopes(scopes).join(" ");
    return SCOPE_PRESET_IDS.find((p) => SCOPE_PRESETS[p].join(" ") === key) ?? "custom";
}

/** Turn one scope on or off; `projects:write` brings `projects:read`, and loses it with it. */
export function toggleScope(scopes: readonly TokenScope[], scope: TokenScope, on: boolean): TokenScope[] {
    const next = new Set(scopes);
    if (on) {
        next.add(scope);
        if (scope === "projects:write") next.add("projects:read");
    } else {
        next.delete(scope);
        if (scope === "projects:read") next.delete("projects:write");
    }
    return sortScopes(next);
}

/** One line per scope for the agent itself (English, like the guide it reads). */
export const SCOPE_FOR_AGENTS: Record<TokenScope, string> = {
    read: "find and read this project's papers (text, figures, tables, references, search); open papers whole, confidential ones only as capped excerpts; ask_paper answers questions about any of them",
    register: "manage the project's literature: register_paper, upload_paper_pdf, import_bibtex, set_paper_note, remove_project_paper (editor role)",
    verify: "run the claim checker against a paper: verify_claim, verify_status (only people mark claims verified)",
    "projects:read": "read the project: files, compile and PDF, outline, search, comments, suggestions, claims, history, BibTeX entries",
    "projects:write": "change the project with the user's role in it: edit and upload files, cite papers, link evidence, comments, suggestions, versions, settings",
    git: "clone and push the project's git repository over HTTPS (user name + token; push needs the editor role)",
};
