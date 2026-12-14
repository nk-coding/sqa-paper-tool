import { beforeEach, describe, expect, it } from "vitest";

import { extractStructure } from "./extract";
import { flattenOutline, type OutlineItem } from "./outline";
import { collapseAll, foldKeys, loadFolds, outlineArrow, reveal, saveFolds, visibleRows } from "./outlineFold";

const MAIN = String.raw`\documentclass{article}
\begin{document}
\section{Intro}
\subsection{Motivation}
\subsubsection{Deep}
\subsection{Scope}
\section{Method}
\section{Results}
\subsection{Tables}
\end{document}
`;

function outline(text = MAIN): OutlineItem[] {
    return flattenOutline([{ fileId: "m", path: "main.tex", structure: extractStructure(text) }], "main.tex");
}

const titles = (items: OutlineItem[], keys: string[], collapsed: ReadonlySet<string>) =>
    visibleRows(items, keys, collapsed).map((r) => r.item.title);

describe("outline rows collapse and remember it per root document", () => {
    const items = outline();
    const keys = foldKeys(items);
    const at = (title: string) => items.findIndex((i) => i.title === title);

    it("hides everything below a collapsed row and nothing else", () => {
        expect(titles(items, keys, new Set([keys[at("Intro")]]))).toEqual(["Intro", "Method", "Results", "Tables"]);
        expect(titles(items, keys, new Set([keys[at("Motivation")]]))).toEqual(
            ["Intro", "Motivation", "Scope", "Method", "Results", "Tables"],
        );
    });

    it("keys rows by what they show, so typing above a section keeps it collapsed", () => {
        const edited = outline(MAIN.replace("\\section{Intro}", "Some new text.\n\\section{Intro}"));
        expect(edited[at("Intro")].from).not.toBe(items[at("Intro")].from);
        expect(foldKeys(edited)).toEqual(keys);
        const twice = foldKeys(outline(MAIN.replace("\\section{Method}", "\\section{Intro}")));
        expect(new Set(twice).size).toBe(twice.length);
    });

    it("collapses every row with children at once, and expanding all clears the set", () => {
        const all = collapseAll(items, keys);
        expect([...all].map((k) => items[keys.indexOf(k)].title)).toEqual(["Intro", "Motivation", "Results"]);
        expect(titles(items, keys, all)).toEqual(["Intro", "Method", "Results"]);
    });

    it("moves with ←/→ like the file tree: expand, into the first child, collapse, out to the parent", () => {
        const none = new Set<string>();
        const closed = new Set([keys[at("Intro")]]);
        expect(outlineArrow("ArrowRight", items, keys, closed, at("Intro"))).toEqual({ kind: "expand", key: keys[at("Intro")] });
        expect(outlineArrow("ArrowRight", items, keys, none, at("Intro"))).toEqual({ kind: "focus", index: at("Motivation") });
        expect(outlineArrow("ArrowRight", items, keys, none, at("Method"))).toBeNull();
        expect(outlineArrow("ArrowLeft", items, keys, none, at("Intro"))).toEqual({ kind: "collapse", key: keys[at("Intro")] });
        expect(outlineArrow("ArrowLeft", items, keys, none, at("Deep"))).toEqual({ kind: "focus", index: at("Motivation") });
        expect(outlineArrow("ArrowLeft", items, keys, closed, at("Intro"))).toBeNull();
        expect(outlineArrow("Enter", items, keys, none, at("Intro"))).toBeNull();
    });

    it("reveals the row under the cursor by opening only the sections that hide it", () => {
        const all = collapseAll(items, keys);
        const shown = reveal(items, keys, all, at("Deep"));
        expect(titles(items, keys, shown)).toEqual(["Intro", "Motivation", "Deep", "Scope", "Method", "Results"]);
        const open = new Set([keys[at("Results")]]);
        expect(reveal(items, keys, open, at("Deep"))).toBe(open);
    });

    describe("in localStorage", () => {
        beforeEach(() => localStorage.clear());

        it("keeps the collapsed rows per project and root document", () => {
            saveFolds("p1", "main.tex", new Set([keys[0]]));
            saveFolds("p1", "drafts/report.tex", new Set(["x"]));
            expect([...loadFolds("p1", "main.tex")]).toEqual([keys[0]]);
            expect([...loadFolds("p1", "drafts/report.tex")]).toEqual(["x"]);
            expect(loadFolds("p2", "main.tex").size).toBe(0);
            saveFolds("p1", "main.tex", new Set());
            saveFolds("p1", "drafts/report.tex", new Set());
            expect(localStorage.length).toBe(0);
        });

        it("ignores a damaged entry", () => {
            localStorage.setItem("sqa-papers-outline-folds-p1", "{not json");
            expect(loadFolds("p1", "main.tex").size).toBe(0);
        });
    });
});
