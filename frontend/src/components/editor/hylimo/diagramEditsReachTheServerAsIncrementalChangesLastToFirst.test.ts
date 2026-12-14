import { describe, expect, it } from "vitest";
import type * as Monaco from "monaco-editor";
import { toContentChanges } from "./document";

/**
 * HyLiMo's server shifts the text it is editing during a drag by the `didChange` ranges it gets,
 * so the editor sends incremental changes, never the full text (`document.ts`). Monaco's ranges all
 * refer to the text before the edit; sent last-to-first, applying them in turn stays correct.
 */
const change = (offset: number, line: number, col: number, len: number, text: string): Monaco.editor.IModelContentChange => ({
    range: { startLineNumber: line, startColumn: col, endLineNumber: line, endColumn: col + len },
    rangeOffset: offset, rangeLength: len, text,
});

describe("didChange from a Monaco edit", () => {
    it("is LSP ranges (0-based) ordered from the end of the text to the start", () => {
        const out = toContentChanges([change(2, 1, 3, 1, "X"), change(10, 2, 4, 0, "yy")]);
        expect(out).toEqual([
            { range: { start: { line: 1, character: 3 }, end: { line: 1, character: 3 } }, text: "yy" },
            { range: { start: { line: 0, character: 2 }, end: { line: 0, character: 3 } }, text: "X" },
        ]);
    });
});
