import { describe, expect, it } from "vitest";

import { figureInsertion, figurePath, figureSnippet, figureStem } from "./figures";
import { symbolInsertion } from "./symbols";

describe("Pasted and dropped figures", () => {
    it("derives a TeX-safe file stem and calls clipboard images 'figure'", () => {
        expect(figureStem("Résumé Chart (final).PNG")).toBe("resume-chart-final");
        expect(figureStem("image.png")).toBe("figure");
        expect(figureStem("")).toBe("figure");
    });

    it("uploads to figures/ under a free name, converting formats pdfLaTeX cannot include to PNG", () => {
        const taken = ["figures/figure.png", "Figures/../x", "figures/FIGURE-2.png"];
        expect(figurePath("image.png", "image/png", taken)).toBe("figures/figure-3.png");
        expect(figurePath("plot.jpeg", "image/jpeg", taken)).toBe("figures/plot.jpg");
        expect(figurePath("anim.gif", "image/gif", [])).toBe("figures/anim.png");
        expect(figurePath("diagram.pdf", "application/pdf", [])).toBe("figures/diagram.pdf");
    });

    it("inserts a figure environment with the caret inside \\caption{}", () => {
        const { text, caret } = figureSnippet("figures/plot.png");
        expect(text).toBe([
            "\\begin{figure}[htbp]",
            "  \\centering",
            "  \\includegraphics[width=\\linewidth]{figures/plot.png}",
            "  \\caption{}",
            "  \\label{fig:plot}",
            "\\end{figure}",
        ].join("\n"));
        expect(text.slice(caret - 9, caret + 1)).toBe("\\caption{}");
    });

    it("puts the snippet on lines of its own, keeping the line's indentation", () => {
        const line = "  Some text here.";
        const ins = figureInsertion("figures/a.png", line, 100, 100 + 7, "  ");
        expect(ins.insert.startsWith("\n  \\begin{figure}")).toBe(true);
        expect(ins.insert.endsWith("\\end{figure}\n  ")).toBe(true);
        expect(ins.insert).toContain("\n    \\centering");
        expect(figureInsertion("figures/a.png", "", 0, 0).insert.startsWith("\\begin{figure}")).toBe(true);
    });
});

describe("Symbol palette", () => {
    it("inserts commands in math as they are and wraps them in $…$ outside math", () => {
        expect(symbolInsertion({ cmd: "\\alpha", glyph: "α" }, true, "")).toEqual({ text: "\\alpha" });
        expect(symbolInsertion({ cmd: "\\alpha", glyph: "α" }, true, "x")).toEqual({ text: "\\alpha " });
        expect(symbolInsertion({ cmd: "\\leq", glyph: "≤" }, false, "x")).toEqual({ text: "$\\leq$" });
        expect(symbolInsertion({ cmd: "\\frac", glyph: "", snippet: "\\frac{${}}{${}}" }, false, "")).toEqual({ template: "$\\frac{${}}{${}}$" });
    });
});
