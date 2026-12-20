import { describe, expect, it } from "vitest";
import { guestRights, rightsOf, roleAtLeast } from "./roles";

describe("annotation rights by role", () => {
    it("lets viewers do nothing", () => {
        expect(rightsOf("viewer")).toEqual({ comment: false, claim: false, suggest: false, decide: false, needsEvidence: false, edit: false });
    });
    it("lets commenters comment and mark passages as needing evidence, share-link guests only comment", () => {
        expect(rightsOf("commenter")).toEqual({ comment: true, claim: false, suggest: false, decide: false, needsEvidence: true, edit: false });
        expect(guestRights(rightsOf("editor"), true)).toMatchObject({ comment: true, claim: true, needsEvidence: false });
        expect(guestRights(rightsOf("commenter"), false).needsEvidence).toBe(true);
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
