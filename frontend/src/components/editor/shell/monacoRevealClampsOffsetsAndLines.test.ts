import { describe, expect, it } from "vitest";
import type * as Monaco from "monaco-editor";
import { revealFromPdfText, revealRange } from "./reveal";

/** The few ITextModel methods reveal.ts uses, over a plain string. */
function model(text: string): Monaco.editor.ITextModel {
    const lines = text.split("\n");
    const starts = lines.map((_, i) => lines.slice(0, i).reduce((n, l) => n + l.length + 1, 0));
    return {
        getValueLength: () => text.length,
        getLineCount: () => lines.length,
        getLineMaxColumn: (l: number) => lines[l - 1].length + 1,
        getLineContent: (l: number) => lines[l - 1],
        getOffsetAt: (p: Monaco.IPosition) => starts[p.lineNumber - 1] + p.column - 1,
    } as unknown as Monaco.editor.ITextModel;
}

describe("reveal on a Monaco model", () => {
    const m = model("first\nsecond line\nthird");

    it("clamps offsets to the text", () => {
        expect(revealRange(m, { from: -3, to: 999 })).toEqual({ from: 0, to: 23 });
        expect(revealRange(m, { from: 6 })).toEqual({ from: 6, to: 6 });
    });

    it("maps a line and 0-based column to an offset, clamped to the line", () => {
        expect(revealRange(m, { line: 2 })).toEqual({ from: 6, to: 6 });
        expect(revealRange(m, { line: 2, column: 7 })).toEqual({ from: 13, to: 13 });
        expect(revealRange(m, { line: 2, column: 99 })).toEqual({ from: 17, to: 17 });
        expect(revealRange(m, { line: 99 })).toEqual({ from: 18, to: 18 });
    });

    it("finds the column of an inverse search from the text around the click", () => {
        expect(revealFromPdfText(m, 2, "second ", "line")).toEqual({ line: 2, column: 7 });
        expect(revealFromPdfText(m, 9, "x", "y")).toEqual({ line: 9 });
    });
});
