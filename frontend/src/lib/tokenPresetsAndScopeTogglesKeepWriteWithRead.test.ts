import { describe, expect, it } from "vitest";
import { DEFAULT_SCOPE_PRESET, SCOPE_FOR_AGENTS, SCOPE_PRESETS, TOKEN_SCOPES, presetOf, toggleScope } from "./tokenScopes";

describe("token presets and scope toggles keep write with read", () => {
    it("knows every backend scope and describes each for agents", () => {
        expect(TOKEN_SCOPES).toEqual(["read", "register", "verify", "projects:read", "projects:write", "git"]);
        for (const s of TOKEN_SCOPES) expect(SCOPE_FOR_AGENTS[s].length).toBeGreaterThan(20);
    });

    it("recognises the presets in any order and everything else as custom", () => {
        expect(presetOf(["projects:read", "verify", "read"])).toBe("readOnly");
        expect(presetOf([...SCOPE_PRESETS.readWrite].reverse())).toBe("readWrite");
        expect(presetOf([...TOKEN_SCOPES])).toBe("all");
        expect(presetOf(["read"])).toBe("custom");
        expect(SCOPE_PRESETS[DEFAULT_SCOPE_PRESET]).not.toContain("git");
    });

    it("brings projects:read along with projects:write and drops write with read", () => {
        expect(toggleScope(["read"], "projects:write", true)).toEqual(["read", "projects:read", "projects:write"]);
        expect(toggleScope(["read", "projects:read", "projects:write"], "projects:read", false)).toEqual(["read"]);
        expect(toggleScope(["read", "projects:read", "projects:write"], "projects:write", false)).toEqual(["read", "projects:read"]);
        expect(toggleScope(["git"], "read", true)).toEqual(["read", "git"]);
    });
});
