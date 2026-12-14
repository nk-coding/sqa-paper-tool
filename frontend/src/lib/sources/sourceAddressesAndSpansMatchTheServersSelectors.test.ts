import { describe, expect, it } from "vitest";
import { selectedLines } from "@/components/sources/monacoText";
import {
    isSourceAddress, linesSelector, paragraphSelector, paragraphsOf, paragraphsTouching, parseLines, parseParagraphs,
    parseSourceAddress, selectorLines, sourceAddress, textLines,
} from "./address";

const NOTE = "# Decision\n\nWe use k = 5\nfor all runs.\n\n\n  \nThe seed is 42.\n";

describe("source addresses", () => {
    it("are written and read in the server's form", () => {
        expect(sourceAddress("eval-py", "3f2a9c1b04de", "L10-L42")).toBe("src:eval-py@3f2a9c1b04de#L10-L42");
        expect(sourceAddress("notes", null, "p:2")).toBe("src:notes#p:2");
        expect(sourceAddress("notes")).toBe("src:notes");
        expect(parseSourceAddress("src:eval-py@3f2a9c1b04de#L10-L42")).toEqual({ scheme: "src", target: "eval-py", version: "3f2a9c1b04de", selector: "L10-L42" });
        expect(parseSourceAddress("file:code/eval.py#L3")).toEqual({ scheme: "file", target: "code/eval.py", version: null, selector: "L3" });
        expect(parseSourceAddress("arxiv:2401.01234#fig:3")).toBeNull();
        expect(isSourceAddress(" src:x")).toBe(true);
        expect(isSourceAddress("arxiv:1#s:2")).toBe(false);
    });

    it("write line and paragraph selectors canonically, ends sorted", () => {
        expect(linesSelector(7)).toBe("L7");
        expect(linesSelector(9, 3)).toBe("L3-L9");
        expect(linesSelector(4, 4)).toBe("L4");
        expect(paragraphSelector(2, 2)).toBe("p:2");
        expect(paragraphSelector(4, 2)).toBe("p:2-4");
        expect(parseLines("L10-42")).toEqual({ start: 10, end: 42 });
        expect(parseLines("L5")).toEqual({ start: 5, end: 5 });
        expect(parseLines("row:3")).toBeNull();
        expect(parseParagraphs("p:2-p:3")).toEqual({ start: 2, end: 3 });
    });
});

describe("a note's lines and paragraphs", () => {
    it("count like the server: any line ending, a final newline ignored, blank lines (spaces too) separate paragraphs", () => {
        expect(textLines("a\r\nb\rc\n")).toEqual(["a", "b", "c"]);
        expect(paragraphsOf(NOTE)).toEqual([{ start: 1, end: 1 }, { start: 3, end: 4 }, { start: 8, end: 8 }]);
    });

    it("turn a paragraph selector into its lines and a line range into the paragraphs it touches", () => {
        expect(selectorLines("p:2", NOTE)).toEqual({ start: 3, end: 4 });
        expect(selectorLines("p:2-3", NOTE)).toEqual({ start: 3, end: 8 });
        expect(selectorLines("p:9", NOTE)).toBeNull();
        expect(selectorLines("L2-L3", NOTE)).toEqual({ start: 2, end: 3 });
        expect(paragraphsTouching(NOTE, { start: 4, end: 8 })).toBe("p:2-3");
        expect(paragraphsTouching(NOTE, { start: 5, end: 7 })).toBeNull();
    });
});

describe("a selection in the viewer", () => {
    const sel = (startLineNumber: number, endLineNumber: number, endColumn: number, empty = false) =>
        ({ startLineNumber, endLineNumber, endColumn, isEmpty: () => empty });

    it("cites whole lines, not the line a selection merely ends at, and a caret cites nothing", () => {
        expect(selectedLines(sel(3, 5, 4))).toEqual({ start: 3, end: 5 });
        expect(selectedLines(sel(3, 6, 1))).toEqual({ start: 3, end: 5 });
        expect(selectedLines(sel(3, 3, 1, true))).toBeNull();
    });
});
