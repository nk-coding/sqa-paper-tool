import { describe, expect, it } from "vitest";

import { extractStructure } from "./extract";
import { flattenOutline, outlineRoot, outlineRoots, type OutlineSource } from "./outline";

const FILES: Record<string, string> = {
    "main.tex": String.raw`\documentclass{article}
\begin{document}
\input{sections/intro}
\input{sections/acronyms}
\end{document}
`,
    "sections/intro.tex": String.raw`\section{Introduction}
`,
    "sections/acronyms.tex": String.raw`\section*{Acronyms}
\input{shared/defs}
`,
    "shared/defs.tex": String.raw`\subsection*{Definitions}
`,
    "drafts/internal-report.tex": String.raw`\documentclass{report}
\begin{document}
\section{Introduction}
\input{drafts/findings}
\input{shared/defs}
\end{document}
`,
    "drafts/findings.tex": String.raw`\section{Findings}
`,
    "scratch/notes.tex": String.raw`\section{Loose notes}
\input{scratch/more}
`,
    "scratch/more.tex": String.raw`\subsection{More notes}
`,
};

const SOURCES: OutlineSource[] = Object.entries(FILES).map(([path, text]) => ({
    fileId: path, path, structure: extractStructure(text),
}));

function outlineWhileOpen(openPath: string | null): [string, string][] {
    return flattenOutline(SOURCES, outlineRoot(SOURCES, "main.tex", openPath)).map((i) => [i.path, i.title]);
}

const MAIN_OUTLINE = [
    ["sections/intro.tex", "Introduction"],
    ["sections/acronyms.tex", "Acronyms"],
    ["shared/defs.tex", "Definitions"],
];

describe("the outline follows the root document the open file belongs to", () => {
    it("lists the main file first, then the other root documents by path", () => {
        expect(outlineRoots(SOURCES, "main.tex")).toEqual(["main.tex", "drafts/internal-report.tex"]);
    });

    it("shows only the main file's tree while the main file, one of its inputs or nothing is open", () => {
        for (const open of ["main.tex", "sections/intro.tex", "sections/acronyms.tex", null, "missing.tex"]) {
            expect(outlineWhileOpen(open)).toEqual(MAIN_OUTLINE);
        }
    });

    it("shows the other root document's own tree while it or one of its inputs is open", () => {
        const report = [
            ["drafts/internal-report.tex", "Introduction"],
            ["drafts/findings.tex", "Findings"],
            ["shared/defs.tex", "Definitions"],
        ];
        expect(outlineWhileOpen("drafts/internal-report.tex")).toEqual(report);
        expect(outlineWhileOpen("drafts/findings.tex")).toEqual(report);
    });

    it("lets the main file claim an input that several root documents share", () => {
        expect(outlineWhileOpen("shared/defs.tex")).toEqual(MAIN_OUTLINE);
    });

    it("shows a file no root document reaches only while it is open, with its own inputs", () => {
        expect(outlineWhileOpen("scratch/notes.tex")).toEqual([
            ["scratch/notes.tex", "Loose notes"],
            ["scratch/more.tex", "More notes"],
        ]);
        expect(outlineWhileOpen("main.tex").some(([path]) => path.startsWith("scratch/"))).toBe(false);
    });

    it("falls back to the other root documents when the main file is unknown", () => {
        expect(outlineRoots(SOURCES, null)).toEqual(["drafts/internal-report.tex", "main.tex"]);
        expect(flattenOutline(SOURCES, null)).toEqual([]);
    });
});
