import { describe, expect, it } from "vitest";
import { lineStart, locateSelection, renderedText, sentenceBefore, type SentenceStart } from "./selectionSource";

const SOURCE = [
    "\\section{Related work}",
    "% a remark nobody sees",
    "Design rationale is rarely written down~\\cite{tang2006,jansen2005}.",
    "Prior studies have shown that \\emph{multi-agent} setups reduce hallucinated arguments.",
    "The model reaches $F_1 = 0.82$ on the ``hard'' split \\citep[p.~3]{casillo2022}.",
    "We call this \\textcolor{red}{DRAFT: rationale mining} for now.",
    "Prior studies have shown nothing else.",
].join("\n");

const picked = (r: { start: number; end: number } | null) => (r ? SOURCE.slice(r.start, r.end) : null);

describe("the rendered text of LaTeX source", () => {
    it("drops commands, braces, comments, math and citations but maps back to the source", () => {
        const p = renderedText("A \\emph{bold} claim~\\cite{x} with $x^2$ % gone\nend");
        expect(p.text.replace(/\s+/g, " ")).toBe("A bold claim with end");
        const at = p.text.indexOf("bold");
        expect(p.map[at]).toBe("A \\emph{".length);
    });
});

describe("a PDF selection finds the source passage it shows", () => {
    it("finds a plain sentence across markup", () => {
        const r = locateSelection(SOURCE, "Prior studies have shown that multi-agent setups reduce hallucinated arguments.", 0);
        expect(picked(r)).toBe("Prior studies have shown that \\emph{multi-agent} setups reduce hallucinated arguments.");
    });

    it("spans citation labels and math TeX rendered, and takes a citation the selection ends on", () => {
        const r = locateSelection(SOURCE, "written down [1, 2].", 0);
        expect(picked(r)).toBe("written down~\\cite{tang2006,jansen2005}");
        const m = locateSelection(SOURCE, "The model reaches F1 = 0.82 on the “hard” split [3, p. 3].", 0);
        expect(picked(m)).toBe("The model reaches $F_1 = 0.82$ on the ``hard'' split \\citep[p.~3]{casillo2022}");
        expect(picked(locateSelection(SOURCE, "rarely written down", 0))).toBe("rarely written down");
    });

    it("never cuts a group in half", () => {
        expect(picked(locateSelection(SOURCE, "shown that multi-", 0))).toBe("shown that \\emph{multi-agent}");
        expect(picked(locateSelection(SOURCE, "agent setups reduce", 0))).toBe("\\emph{multi-agent} setups reduce");
    });

    it("opens a group only when its command is right before, never over half a sentence", () => {
        const src = "\\textbf{The posts, issues, and discussions must be relevant to decisions.} Although we";
        const r = locateSelection(src, "relevant to decisions. Although we", 0);
        expect(src.slice(r!.start, r!.end)).toBe("relevant to decisions.} Although we");
    });

    it("does not chain a short word that only occurs further on", () => {
        expect(picked(locateSelection(SOURCE, "arguments. Fig. 4. A", 0))).toBe("arguments.");
    });

    it("finds text inside a coloured argument without the colour name", () => {
        const r = locateSelection(SOURCE, "DRAFT: rationale mining", 0);
        expect(picked(r)).toBe("DRAFT: rationale mining");
    });

    it("picks the occurrence nearest the hint when the words repeat", () => {
        const second = lineStart(SOURCE, 7);
        const r = locateSelection(SOURCE, "Prior studies have shown", second);
        expect(r?.start).toBe(second);
        const first = locateSelection(SOURCE, "Prior studies have shown", lineStart(SOURCE, 4));
        expect(first?.start).toBe(lineStart(SOURCE, 4));
    });

    it("joins a selection that a line break hyphenated and that runs over several source lines", () => {
        const r = locateSelection(SOURCE, "hallucin-ated arguments. The model reaches", 0);
        expect(picked(r)).toBe("hallucinated arguments.\nThe model reaches");
    });

    it("gives null for text the source does not have", () => {
        expect(locateSelection(SOURCE, "Figure 3: an entirely different caption", 0)).toBeNull();
    });
});

describe("the build's positions place a selection's start", () => {
    const at = (line: number, col: number, page: number, x: number, y: number, side: "start" | "end" = "start"): SentenceStart => ({
        path: "main.tex", line, col, side, pos: { page, x, y, h: 10 },
    });
    const sentences = [at(3, 0, 1, 72, 100), at(3, 40, 1, 300, 100), at(4, 0, 1, 72, 112), at(4, 0, 1, 200, 112, "end"), at(5, 0, 2, 72, 80)];

    it("gives the last sentence that starts before the point, on its line or above", () => {
        expect(sentenceBefore(sentences, { page: 1, x: 350, y: 96 })).toMatchObject({ line: 3, col: 40 });
        expect(sentenceBefore(sentences, { page: 1, x: 150, y: 96 })).toMatchObject({ line: 3, col: 0 });
        expect(sentenceBefore(sentences, { page: 1, x: 90, y: 140 })).toMatchObject({ line: 4, col: 0 });
        expect(sentenceBefore(sentences, { page: 2, x: 60, y: 60 })).toMatchObject({ line: 4 });
    });

    it("gives null before the first sentence", () => {
        expect(sentenceBefore(sentences, { page: 1, x: 10, y: 20 })).toBeNull();
    });
});
