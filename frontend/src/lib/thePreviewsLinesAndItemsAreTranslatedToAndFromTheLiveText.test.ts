// Guard: the preview PDF with suggestions belongs to another text than the live one, so jumps between
// PDF and source translate lines both ways, items are marked where they stand in the preview, a deletion
// is a thin bar, and a LaTeX error names the suggestion on its line.
import { describe, expect, it } from "vitest";
import type { ItemMark } from "@/components/pdf/mark";
import { previewMarks } from "@/components/editor/pdf/usePreviewView";
import type { Anchor } from "@/lib/annotations/types";
import { culpritOf, inPreview, liveLine, previewLine, type PreviewChange, type SuggestionPreview } from "./suggestionPreview";

const LIVE = "one\ntwo\nthree\nfour\nfive\n";
/** "two" becomes three lines, "four\n" goes. */
const TEXT = "one\nA\nB\nC\nthree\nfive\n";
const change = (id: string, start: number, end: number, replacement: string, new_start: number): PreviewChange => ({
    id, anchor_id: `a-${id}`, file_id: "f", path: "main.tex", start, end, replacement, new_start, new_end: new_start + replacement.length,
});
const P: SuggestionPreview = {
    id: "p", status: "success", main_path: "main.tex", pdf_url: "x", skipped: [], errors: [],
    changes: [change("grow", 4, 7, "A\nB\nC", 4), change("gone", 14, 19, "", 16)],
    anchors: { "a-thread": { file_id: "f", path: "main.tex", start: 10, end: 15 } }, texts: { f: TEXT },
};

describe("the preview's text", () => {
    it("maps lines of the PDF to the live text", () => {
        expect([1, 2, 3, 4, 5, 6].map((n) => liveLine(P, "main.tex", n, LIVE))).toEqual([1, 2, 2, 2, 3, 5]);
        expect(liveLine(P, "other.tex", 7, LIVE)).toBe(7);
    });

    it("maps lines of the live text to the PDF", () => {
        expect([1, 2, 3, 5].map((n) => previewLine(P, "main.tex", n, LIVE))).toEqual([1, 2, 5, 6]);
    });

    it("places an item at its preview offsets and orphans one it does not know", () => {
        const item = (id: string) => ({ anchor: { id, file_id: "f", path: "main.tex", start: 8, end: 13, state: "fuzzy" } as Anchor });
        expect(inPreview(P, item("a-thread")).anchor).toMatchObject({ start: 10, end: 15, state: "ok" });
        expect(inPreview(P, item("new")).anchor.state).toBe("orphaned");
    });

    it("names the suggestion at an error's line", () => {
        expect(culpritOf(P, { file: "main.tex", line: 3 })?.id).toBe("grow");
        expect(culpritOf(P, { file: "main.tex", line: 1 })).toBeNull();
        expect(culpritOf(P, { file: null, line: null })).toBeNull();
    });
});

describe("the preview's marks", () => {
    const found = (key: string, over: Partial<ItemMark> = {}): ItemMark => ({ key, pages: [{ page: 1, rects: [[0, 0, 9, 9]] }], segments: ["A"], tone: "suggestion", ...over });
    const at = { page: 2, x: 50, y: 100, h: 12 };
    const ready = { status: "ready" as const, items: { "a-gone": { start: at, end: at } }, sentences: [] };

    it("keeps found words, draws a thin bar for a deletion and never the line around it", () => {
        const marks = previewMarks(P, [found("grow"), found("gone", { segments: [] })], ready);
        expect(marks.map((m) => m.key)).toEqual(["grow", "gone"]);
        expect(marks[1].pages[0].page).toBe(2);
        const [left, , right] = marks[1].pages[0].rects[0];
        expect(right - left).toBe(3);
    });

    it("leaves out what has neither an exact place nor words", () => {
        expect(previewMarks(P, [found("grow", { segments: [] })], null)).toEqual([]);
    });
});
