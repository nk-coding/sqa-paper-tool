import { describe, expect, it } from "vitest";
import { importedEntries } from "./relatedApi";

// The server's `created` counts the linked entries that needed a new store paper: a subset of
// `added`. Adding both reported "3 entries imported." for a file of two entries.
describe("a BibTeX import counts every linked entry once", () => {
    it("reports the linked entries, whether they matched an existing paper or made a new one", () => {
        expect(importedEntries({ added: 2, created: 1, skipped: 0 })).toBe(2);
        expect(importedEntries({ added: 2, created: 2, skipped: 0 })).toBe(2);
    });

    it("leaves skipped entries out", () => {
        expect(importedEntries({ added: 1, created: 0, skipped: 3 })).toBe(1);
    });
});
