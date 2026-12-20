// @vitest-environment node
import { describe, expect, it } from "vitest";
import { firstSpan, markScrollTarget } from "./mark";
import { matchPassage, mergeLineRects, passageSegments } from "./passageMatch";

const LATEX =
    "The software architecture of a system consists of the structures required to understand the system \\cite{bass2021software}. " +
    "When making architecture \\textit{decisions}, architects need to consider multiple factors % a comment\n" +
    "like the application domain.";

/** How pdf.js joins a page's text items: no separators, the line-end hyphen kept, ligatures as glyphs. */
const PAGE =
    "1 INTRODUCTION" +
    "The software architecture of a system consists of the struc-" +
    "tures required to understand the system [3]. When making architec-" +
    "ture decisions, architects need to consider multiple factors like the ap-" +
    "plication domain. Other text follows here and the software architecture of a system is mentioned again.";

const slice = (text: string, m: { start: number; end: number } | null) => (m ? text.slice(m.start, m.end) : null);

describe("pdf mark follows the words of the source passage", () => {
    it("cuts the source into the runs it renders, without commands, cites and comments", () => {
        const runs = passageSegments(LATEX);
        expect(runs).toHaveLength(2);
        expect(runs[0]).toBe("The software architecture of a system consists of the structures required to understand the system");
        expect(runs[1]).toContain("When making architecture decisions, architects");
        expect(runs[1]).not.toContain("comment");
        expect(passageSegments("see the value $x^2$ and also \\ref{fig:1} for more, $y$ is")).toEqual(["see the value", "and also", "for more,"]);
    });

    it("finds the passage across line-end hyphens and spans the rendered citation", () => {
        const hit = slice(PAGE, matchPassage(PAGE, passageSegments(LATEX)));
        expect(hit?.startsWith("The software architecture")).toBe(true);
        expect(hit).toContain("[3]");
        expect(hit?.endsWith("plication domain.")).toBe(true);
        expect(hit).not.toContain("Other text");
    });

    it("takes in the citation a passage ends or starts with", () => {
        // The source passage ends with its cite; the page shows the numbers after the last word.
        const page = "in general [14]. They retrieve through embeddings [10], [12], [14] or knowledge graphs [11], [13] in fixed pipelines";
        const runs = passageSegments("They retrieve through embeddings~\\cite{a,b,c}");
        expect(runs).toEqual(["They retrieve through embeddings", ""]);
        expect(slice(page, matchPassage(page, runs))).toBe("They retrieve through embeddings [10], [12], [14]");
        const lead = passageSegments("\\citet{x} retrieve through embeddings in fixed pipelines.");
        expect(lead[0]).toBe("");
        expect(slice("as Smith et al. (2024) retrieve through embeddings in fixed pipelines.", matchPassage("as Smith et al. (2024) retrieve through embeddings in fixed pipelines.", lead))).toBe("(2024) retrieve through embeddings in fixed pipelines.");
        expect(slice("is shown in Section 3.2 here", matchPassage("is shown in Section 3.2 here", passageSegments("is shown in Section~\\ref{sec:x}.")))).toBe("is shown in Section 3.2");
        // Math at the end renders unpredictably: no empty run, the mark stops at the words.
        expect(passageSegments("the value of $x^2$")).toEqual(["the value of"]);
    });

    it("matches ligature glyphs to the letters of the source", () => {
        const page = "We find the eﬀect of ﬁne-grained decisions.";
        expect(slice(page, matchPassage(page, passageSegments("the effect of fine-grained decisions")))).toBe("the eﬀect of ﬁne-grained decisions");
    });

    it("takes the occurrence inside the SyncTeX region when the words stand twice", () => {
        const runs = passageSegments("the software architecture of a system");
        const second = PAGE.lastIndexOf("the software architecture");
        const m = matchPassage(PAGE, runs, (offset) => offset >= second - 5);
        expect(m?.start).toBe(second);
    });

    it("marks the part of a passage that a page break cut, on both pages", () => {
        const runs = passageSegments("Architects document decisions rarely and the rationale behind them even more rarely in practice.");
        const page1 = "Some text before. Architects document decisions rarely and the rationale";
        const page2 = "behind them even more rarely in practice. Next paragraph.";
        expect(slice(page1, matchPassage(page1, runs))).toBe("Architects document decisions rarely and the rationale");
        expect(slice(page2, matchPassage(page2, runs))).toBe("behind them even more rarely in practice.");
    });

    it("follows a passage from the end of one column into the next", () => {
        // pdf.js lists the left column first: the passage's end there, then the right column's start.
        const page = "left column text. A passage starts at the foot of the left" + "column and ends at the head of the right one. Right column goes on.";
        const m = matchPassage(page, passageSegments("A passage starts at the foot of the left column and ends at the head of the right one."));
        expect(slice(page, m)).toBe("A passage starts at the foot of the leftcolumn and ends at the head of the right one.");
    });

    it("gives up rather than marking words that only happen to occur", () => {
        expect(matchPassage(PAGE, passageSegments("entirely different words that are nowhere"))).toBeNull();
    });

    it("merges the rects of one line, keeps columns and lines apart and pads them", () => {
        const boxes = mergeLineRects([
            { left: 10, top: 100, right: 60, bottom: 110 },
            { left: 58, top: 101, right: 120, bottom: 110 },
            { left: 10, top: 112, right: 90, bottom: 122 },
            { left: 300, top: 100, right: 380, bottom: 110 },
        ], 1);
        expect(boxes).toEqual([
            { left: 9, top: 99, right: 121, bottom: 111 },
            { left: 299, top: 99, right: 381, bottom: 111 },
            { left: 9, top: 111, right: 91, bottom: 123 },
        ]);
    });

    it("scrolls only to a mark that is off-screen", () => {
        expect(markScrollTarget({ top: 120, bottom: 160 }, 100, 400)).toBeNull();
        expect(markScrollTarget({ top: 900, bottom: 940 }, 100, 400)).toBe(720);
        expect(markScrollTarget({ top: 900, bottom: 1400 }, 100, 400)).toBe(876);
        const mark = { pages: [{ page: 3, rects: [[72, 300, 400, 310], [72, 312, 300, 322]] }], segments: [], tone: "thread" as const, nonce: 1 };
        expect(firstSpan(mark)).toEqual({ page: 3, top: 300, bottom: 322 });
    });
    it("matches LaTeX quotes (``…'') against the typographic “…” of the PDF", () => {
        const page = "Such advantage was also mentioned. For instance, P2 noted that “Compared to practitioners, LLMs are typically able”. Besides, some arguments.";
        const latex = "For instance, P2 noted that ``\\textit{Compared to practitioners, LLMs are typically able}''.";
        expect(slice(page, matchPassage(page, passageSegments(latex)))).toBe("For instance, P2 noted that “Compared to practitioners, LLMs are typically able”.");
    });
});
