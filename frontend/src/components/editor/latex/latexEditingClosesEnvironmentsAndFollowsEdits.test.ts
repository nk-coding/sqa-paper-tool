import { describe, expect, it } from "vitest";

import { mapOffset, mapThroughEvents } from "./docs";
import { alreadyClosed, environmentClosing } from "./editing";
import { extractStructure } from "./extract";
import { mathAt } from "./mathPreview";
import { latexFolds, type LineView } from "./outlineProviders";

function lines(text: string): LineView {
    const all = text.split("\n");
    const starts = all.reduce<number[]>((acc, _l, i) => (i ? [...acc, acc[i - 1] + all[i - 1].length + 1] : [0]), []);
    return {
        lineAt: (o) => starts.filter((s) => s <= o).length,
        text: (n) => all[n - 1] ?? "",
        lineCount: all.length,
    };
}

describe("LaTeX editing on Monaco", () => {
    it("closes \\begin{x} with \\end{x} when the brace is typed, unless already closed", () => {
        expect(environmentClosing("  \\begin{itemize}", "", "  ")).toEqual({ text: "\n    \n  \\end{itemize}", caret: 5 });
        expect(environmentClosing("\\begin{quote}", "\nx\n\\end{quote}", "  ")).toBeNull();
        expect(environmentClosing("\\textbf{x}", "", "  ")).toBeNull();
        expect(alreadyClosed("\\begin{a}\\end{a}", "a")).toBe(false);
    });

    it("maps parsed offsets through Monaco content changes", () => {
        // Insert "XY" at 5, delete [10, 12) — reported descending, relative to the old text.
        const changes = [
            { rangeOffset: 10, rangeLength: 2, text: "" },
            { rangeOffset: 5, rangeLength: 0, text: "XY" },
        ];
        expect(mapOffset(changes, 3, 1)).toBe(3);
        expect(mapOffset(changes, 5, -1)).toBe(5);
        expect(mapOffset(changes, 5, 1)).toBe(7);
        expect(mapOffset(changes, 11, -1)).toBe(12);
        expect(mapOffset(changes, 20, 1)).toBe(20);
        const src = "\\section{A}\nText $x$.";
        const s = extractStructure(src);
        const moved = mapThroughEvents(s, [[{ rangeOffset: 0, rangeLength: 0, text: "% c\n" }]], src.length + 4);
        expect(moved.sections[0].from).toBe(4);
        expect(moved.math[0].bodyFrom - moved.math[0].from).toBe(1);
    });

    it("folds sections up to the next heading, environments up to their \\end, and % region markers", () => {
        const src = [
            "\\begin{document}", "\\section{A}", "text", "", "\\subsection{B}", "\\begin{itemize}", "\\item x", "\\end{itemize}",
            "\\section{C}", "% region notes", "y", "% endregion", "\\end{document}",
        ].join("\n");
        const folds = latexFolds(extractStructure(src), lines(src));
        expect(folds).toEqual(expect.arrayContaining([
            { start: 2, end: 8 }, { start: 5, end: 8 }, { start: 9, end: 12 }, { start: 6, end: 7 }, { start: 1, end: 12 },
            { start: 10, end: 12, kind: "region" },
        ]));
    });

    it("previews the innermost math span under the mouse", () => {
        const s = extractStructure("a $x$ \\begin{equation} y \\text{$z$} \\end{equation}");
        expect(mathAt(s.math, 3)?.env).toBeNull();
        expect(mathAt(s.math, 1)).toBeNull();
        expect(mathAt(s.math, 24)?.env).toBe("equation");
    });
});
