// @vitest-environment node
import { describe, expect, it } from "vitest";
import { findAll, foldCase, locate, stepMatch } from "./findText";

describe("find text", () => {
    it("finds every literal occurrence, case ignored, without overlaps", () => {
        expect(findAll("Aa aA aaa", "aa")).toEqual([{ start: 0, end: 2 }, { start: 3, end: 5 }, { start: 6, end: 8 }]);
        expect(findAll("a.b a+b", ".")).toEqual([{ start: 1, end: 2 }]);
        expect(findAll("text", "  ")).toEqual([]);
    });

    it("keeps every character's place when folding case", () => {
        expect(foldCase("İstanbul").length).toBe("İstanbul".length);
    });

    it("maps a match across pieces back to its nodes", () => {
        const pieces = [{ node: "a", start: 0 }, { node: "b", start: 4 }, { node: "c", start: 9 }];
        // "chaos engineering" spread over "cha", "os en", "gineering"
        expect(locate(pieces, 2)).toEqual({ node: "a", offset: 2 });
        expect(locate(pieces, 4)).toEqual({ node: "b", offset: 0 });
        expect(locate(pieces, 4, true)).toEqual({ node: "a", offset: 4 });
        expect(locate(pieces, 11, true)).toEqual({ node: "c", offset: 2 });
    });

    it("steps through matches and wraps at both ends", () => {
        expect(stepMatch(0, 3, 1)).toBe(1);
        expect(stepMatch(0, 3, -1)).toBe(3);
        expect(stepMatch(3, 3, 1)).toBe(1);
        expect(stepMatch(1, 3, -1)).toBe(3);
        expect(stepMatch(2, 0, 1)).toBe(0);
    });
});
