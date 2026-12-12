// @vitest-environment node
import { describe, expect, it } from "vitest";
import { forwardSearchRange, lineSpan, parseSyncTex } from "./index";

const PT = 65781.76;
const sp = (pt: number) => Math.round(pt * PT);

/** An hbox (typeset line) at `bottom` from x=72 to 472 with elements `[line, x]`; tagged like TeX
 *  tags a paragraph's lines: with the line where the paragraph ended (`tag`). */
function hbox(tag: number, bottom: number, elements: [number, number][]): string[] {
    return [
        `(1,${tag}:${sp(72)},${sp(bottom)}:${sp(400)},${sp(8)},${sp(2)}`,
        ...elements.map(([line, x]) => `x1,${line}:${sp(x)},${sp(bottom)}`),
        ")",
    ];
}

/** Page 1: a paragraph of lines 4–6 over three typeset lines (line 3's text ends the first one
 *  half-way); page 2: the paragraph of line 9 goes on. */
const SYNCTEX = [
    "SyncTeX Version:1",
    "Input:1:./main.tex",
    "Output:pdf",
    "Magnification:1000",
    "Unit:1",
    "X Offset:0",
    "Y Offset:0",
    "Content:",
    "{1",
    `[1,1:${sp(72)},${sp(700)}:${sp(400)},${sp(600)},0`,
    ...hbox(7, 100, [[3, 72], [3, 150], [4, 260], [4, 400]]),
    ...hbox(7, 112, [[4, 72], [5, 200], [5, 420]]),
    ...hbox(7, 124, [[6, 72], [6, 180], [7, 300]]),
    ...hbox(10, 300, [[9, 72], [9, 300]]),
    "]",
    "}1",
    "{2",
    `[1,1:${sp(72)},${sp(700)}:${sp(400)},${sp(600)},0`,
    ...hbox(10, 80, [[9, 72], [9, 200]]),
    "]",
    "}2",
    "Postamble:",
].join("\n");

describe("synctex range gives the boxes of every typeset line of a source range", () => {
    const sync = parseSyncTex(SYNCTEX);

    it("gives one box per typeset line, cut where other source lines share it", () => {
        const [p] = forwardSearchRange(sync, "main.tex", 4, 6);
        expect(p.page).toBe(1);
        expect(p.rects).toHaveLength(3);
        const [first, second, third] = p.rects;
        // Line 3 fills the first typeset line up to x=260: the mark starts there, ends at the box end.
        expect(first[0]).toBeCloseTo(260, 1);
        expect(first[2]).toBeCloseTo(472, 1);
        // The second line holds lines 4 and 5 only: the whole typeset line.
        expect(second[0]).toBeCloseTo(72, 1);
        expect(second[2]).toBeCloseTo(472, 1);
        // The third ends where line 7 begins.
        expect(third[2]).toBeCloseTo(300, 1);
        // Full line height: baseline minus height down to below the baseline.
        expect(second[1]).toBeCloseTo(104, 1);
        expect(second[3]).toBeGreaterThan(112);
    });

    it("splits a passage over two pages", () => {
        const pages = forwardSearchRange(sync, "main.tex", 9, 9);
        expect(pages.map((p) => p.page)).toEqual([1, 2]);
        expect(pages.every((p) => p.rects.length === 1)).toBe(true);
    });

    it("falls back to the one-line search when no line with boxes follows and knows no other file", () => {
        const pages = forwardSearchRange(sync, "main.tex", 60, 60); // past the last recorded line
        expect(pages).toHaveLength(1);
        expect(pages[0].rects).toHaveLength(1);
        expect(forwardSearchRange(sync, "other.tex", 1, 3)).toEqual([]);
    });

    it("turns a character range into its first and last source line", () => {
        const text = "one\ntwo\nthree\n";
        expect(lineSpan(text, 0, 3)).toEqual({ from: 1, to: 1 });
        expect(lineSpan(text, 5, 10)).toEqual({ from: 2, to: 3 });
        // A range that ends with the line break stays on its line.
        expect(lineSpan(text, 4, 8)).toEqual({ from: 2, to: 2 });
        expect(lineSpan(text, 9, 9)).toEqual({ from: 3, to: 3 });
    });
});

describe("lines inside a macro argument take the boxes of the line TeX filed them under", () => {
    // Line 8 has no records (like the first lines of `\textcolor{black}{…}`: TeX typesets the
    // argument only after reading it and tags its text with the closing line, here 9).
    const sync = parseSyncTex(SYNCTEX);

    it("gives line 8 the region of line 9 instead of a guessed box", () => {
        expect(forwardSearchRange(sync, "main.tex", 8, 8)).toEqual(forwardSearchRange(sync, "main.tex", 9, 9));
    });

    it("leaves a range alone that has records of its own", () => {
        const [p] = forwardSearchRange(sync, "main.tex", 4, 4);
        expect(p.page).toBe(1);
    });
});
