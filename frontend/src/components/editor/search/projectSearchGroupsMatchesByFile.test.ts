import { describe, expect, it } from "vitest";
import type { FileResult, SearchMatch, SearchOptions } from "./api";
import { expectedCounts, previewParts, replacementPreview, resultRows } from "./results";

const match = (from: number, text: string, before = "", after = ""): SearchMatch => ({
    from, to: from + text.length, line: 1, before, cut_before: false, match: text, after,
});

const files: FileResult[] = [
    { file_id: "a", path: "main.tex", generated: null, count: 2, matches: [match(0, "x"), match(5, "x")] },
    { file_id: "b", path: "sections/intro.tex", generated: null, count: 1, matches: [match(3, "x")] },
];

const opts = (o: Partial<SearchOptions>): SearchOptions => ({
    q: "", regex: false, case: false, word: false, include: "", exclude: "", ...o,
});

describe("project search results", () => {
    it("lists each file followed by its matches and hides collapsed files' matches", () => {
        const rows = resultRows(files, new Set(["a"]));
        expect(rows.map((r) => r.key)).toEqual(["a", "b", "b:3"]);
        const first = rows[1];
        expect(first.kind === "file" && [first.name, first.folder]).toEqual(["intro.tex", "sections"]);
        expect(resultRows(files, new Set()).filter((r) => r.kind === "match")).toHaveLength(3);
    });

    it("splits the preview around the highlighted match, shortening long text before it", () => {
        expect(previewParts(match(10, "attention", "    We use ", " heads."))).toEqual({
            before: "We use ", match: "attention", after: " heads.",
        });
        const long = previewParts(match(80, "x", "a".repeat(40)));
        expect(long.before).toBe("…" + "a".repeat(24));
        expect(previewParts({ ...match(80, "x", "abc"), cut_before: true }).before).toBe("…abc");
    });

    it("previews replacements with the in-editor rules", () => {
        expect(replacementPreview(opts({ q: "x" }), "x", "$1\\n")).toBe("$1\\n");
        const re = opts({ q: "(\\w+) heads", regex: true });
        expect(replacementPreview(re, "attention heads", "$1-$$-$&\\n")).toBe("attention-$-attention heads\n");
        expect(replacementPreview(opts({ q: "(", regex: true }), "(", "y")).toBe("y");
    });

    it("sends the counts the user saw", () => {
        expect(expectedCounts(files)).toEqual({ a: 2, b: 1 });
    });
});
