import { describe, expect, it } from "vitest";

import { currentOutlineIndex, flattenOutline, resolveTexPath } from "./outline";
import { extractStructure } from "./extract";

const MAIN = String.raw`\documentclass{article}
\newcommand{\R}{\mathbb{R}}
\DeclareMathOperator*{\argmax}{arg\,max}
\begin{document}
\section{Introduction}\label{sec:intro}
We build on \citep[p.~3]{vaswani2017, devlin2019} and \cref{fig:arch}.
\input{sections/method}
\section*{Acknowledgements}
\end{document}
`;

const METHOD = String.raw`\subsection{Model \emph{design} for $\alpha$}
Inline $x^2$ and display:
\begin{equation}
  y = \R x \label{eq:y}
\end{equation}
\begin{figure}[t]
  \includegraphics[width=\linewidth]{img/arch.png}
  \label{fig:arch}
  \caption{The \textbf{architecture}.}
\end{figure}
\paragraph{Details} see \ref{eq:y}. % a comment
`;

describe("LaTeX structure and outline", () => {
    const main = extractStructure(MAIN);
    const method = extractStructure(METHOD);

    it("extracts sections with levels, star flags, plain titles and lines", () => {
        expect(main.sections.map((s) => [s.cmd, s.level, s.starred, s.title, s.line])).toEqual([
            ["section", 2, false, "Introduction", 5],
            ["section", 2, true, "Acknowledgements", 8],
        ]);
        expect(method.sections[0].title).toBe("Model design for $\\alpha$");
        expect(METHOD.slice(method.sections[0].titleFrom, method.sections[0].titleTo)).toBe("Model \\emph{design} for $\\alpha$");
        expect(method.sections[0].to).toBe(METHOD.indexOf("}\nInline") + 1);
    });

    it("collects labels, citation keys with argument ranges, references and includes", () => {
        expect(main.labels.map((l) => l.name)).toEqual(["sec:intro"]);
        const cite = main.cites[0];
        expect(cite.cmd).toBe("citep");
        expect(cite.keys).toEqual(["vaswani2017", "devlin2019"]);
        expect(MAIN.slice(cite.argFrom, cite.argTo)).toBe("vaswani2017, devlin2019");
        expect(MAIN.slice(cite.from, cite.to)).toBe("\\citep[p.~3]{vaswani2017, devlin2019}");
        expect(main.refs.map((r) => [r.cmd, r.keys])).toEqual([["cref", ["fig:arch"]]]);
        expect(main.includes.map((i) => [i.cmd, i.path, i.line])).toEqual([["input", "sections/method", 7]]);
        expect(main.documentClass).toBe("article");
    });

    it("records project macros for KaTeX, including math operators", () => {
        expect(main.macros).toEqual([
            { name: "\\R", body: "\\mathbb{R}" },
            { name: "\\argmax", body: "\\operatorname*{arg\\,max}" },
        ]);
    });

    it("finds floats with captions and labels, math ranges and comments", () => {
        expect(method.floats).toHaveLength(1);
        expect(method.floats[0]).toMatchObject({ env: "figure", caption: "The architecture.", label: "fig:arch", line: 6 });
        expect(method.labels.find((l) => l.name === "fig:arch")?.context).toBe("The architecture.");
        const kinds = method.math.map((m) => [m.display, m.env, METHOD.slice(m.bodyFrom, m.bodyTo).trim()]);
        expect(kinds).toEqual([
            [false, null, "\\alpha"],
            [false, null, "x^2"],
            [true, "equation", "y = \\R x \\label{eq:y}"],
        ]);
        expect(method.comments).toHaveLength(1);
        expect(method.labels.map((l) => l.name)).toContain("eq:y");
    });

    it("expands \\input in place and nests floats under their section", () => {
        const items = flattenOutline(
            [
                { fileId: "m", path: "main.tex", structure: main },
                { fileId: "s", path: "sections/method.tex", structure: method },
            ],
            "main.tex",
        );
        expect(items.map((i) => [i.kind, i.title, i.path, i.depth])).toEqual([
            ["section", "Introduction", "main.tex", 0],
            ["section", "Model design for $\\alpha$", "sections/method.tex", 1],
            ["figure", "The architecture.", "sections/method.tex", 2],
            ["section", "Details", "sections/method.tex", 2],
            ["section", "Acknowledgements", "main.tex", 0],
        ]);
        expect(currentOutlineIndex(items, "s", METHOD.indexOf("Inline"))).toBe(1);
        expect(currentOutlineIndex(items, "m", MAIN.indexOf("\\end{document}"))).toBe(4);
    });

    it("resolves include targets with and without extension, relative to the including file", () => {
        const known = new Set(["sections/method.tex", "sections/parts/a.tex"]);
        expect(resolveTexPath("sections/method", "main.tex", (p) => known.has(p))).toBe("sections/method.tex");
        expect(resolveTexPath("parts/a", "sections/method.tex", (p) => known.has(p))).toBe("sections/parts/a.tex");
        expect(resolveTexPath("missing", "main.tex", (p) => known.has(p))).toBeNull();
    });
});
