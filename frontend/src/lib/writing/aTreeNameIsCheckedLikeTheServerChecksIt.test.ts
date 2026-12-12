import { describe, expect, it } from "vitest";
import { ancestorDirs, isValidName, isValidPath } from "./tree";

describe("a tree name is checked like the server checks it", () => {
    it("takes ordinary names, including one that is all extension", () => {
        expect(isValidName("chapter 2.tex")).toBe(true);
        expect(isValidName(".latexmkrc")).toBe(true);
        expect(isValidName("  intro.tex  ")).toBe(true);
    });

    it("refuses what is empty once trimmed", () => {
        expect(isValidName("   ")).toBe(false);
    });

    it("refuses a path in a rename but takes one for a new entry", () => {
        expect(isValidName("sections/intro.tex")).toBe(false);
        expect(isValidName("sections/intro.tex", true)).toBe(true);
        expect(isValidName("sections//intro.tex", true)).toBe(false);
    });

    it("refuses the segments the server refuses", () => {
        for (const bad of [".", "..", ".git", "-draft.tex", "a\\b", "bell\u0007.tex", "a".repeat(256)]) {
            expect(isValidName(bad, true)).toBe(false);
        }
        expect(isValidPath(`${"a/".repeat(256)}b`)).toBe(false);
        expect(isValidName("a".repeat(255))).toBe(true);
    });

    it("lists the folders a path hangs in, outermost first", () => {
        expect(ancestorDirs("a/b/c.tex")).toEqual(["a", "a/b"]);
        expect(ancestorDirs("main.tex")).toEqual([]);
    });
});
