import { describe, expect, it } from "vitest";
import { rightsOf, roleAtLeast } from "./roles";

describe("annotation rights by role", () => {
    it("lets viewers do nothing", () => {
        expect(rightsOf("viewer")).toEqual({ comment: false, claim: false, suggest: false, decide: false, edit: false });
    });
    it("lets commenters comment only", () => {
        expect(rightsOf("commenter")).toEqual({ comment: true, claim: false, suggest: false, decide: false, edit: false });
    });
    it("lets editors and owners do everything", () => {
        for (const r of ["editor", "owner"] as const) expect(Object.values(rightsOf(r)).every(Boolean)).toBe(true);
    });
    it("orders roles", () => {
        expect(roleAtLeast("owner", "editor")).toBe(true);
        expect(roleAtLeast("commenter", "editor")).toBe(false);
        expect(roleAtLeast(null, "viewer")).toBe(false);
    });
});
