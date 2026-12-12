import { describe, expect, it } from "vitest";

import { ENVIRONMENTS } from "./data/environments";
import { detectCompletion, environmentTemplate } from "./completion";
import { toMonacoSnippet } from "./snippet";

describe("LaTeX completion contexts", () => {
    it("completes the key after the last comma of a citation list", () => {
        const before = "as shown \\cite{a,b";
        expect(detectCompletion(before)).toEqual({ kind: "cite", cmd: "cite", from: before.length - 1, prefix: "b", existing: ["a"] });
    });

    it("handles natbib/biblatex variants, optional arguments and spaces after commas", () => {
        const before = "\\citep[see][p.~4]{vaswani2017, dev";
        expect(detectCompletion(before)).toMatchObject({ kind: "cite", cmd: "citep", prefix: "dev", existing: ["vaswani2017"] });
        expect(detectCompletion("\\parencite{")).toMatchObject({ kind: "cite", prefix: "", existing: [] });
        expect(detectCompletion("\\textcite*{x")).toMatchObject({ kind: "cite", cmd: "textcite", prefix: "x" });
    });

    it("completes labels in reference commands", () => {
        expect(detectCompletion("see \\eqref{eq:")).toMatchObject({ kind: "ref", cmd: "eqref", prefix: "eq:" });
        expect(detectCompletion("\\cref{fig:a,sec:")).toMatchObject({ kind: "ref", prefix: "sec:", existing: ["fig:a"] });
    });

    it("completes environments after \\begin{ and \\end{", () => {
        expect(detectCompletion("  \\begin{ite")).toEqual({ kind: "environment", from: 9, prefix: "ite", closing: false });
        expect(detectCompletion("\\end{")).toMatchObject({ kind: "environment", closing: true, prefix: "" });
    });

    it("completes files and packages", () => {
        expect(detectCompletion("\\includegraphics[width=3cm]{img/")).toMatchObject({ kind: "file", cmd: "includegraphics", prefix: "img/" });
        expect(detectCompletion("\\input{sec")).toMatchObject({ kind: "file", cmd: "input", prefix: "sec" });
        expect(detectCompletion("\\usepackage[utf8]{inp")).toMatchObject({ kind: "package", prefix: "inp" });
    });

    it("completes command names but not after a line break \\\\ or in closed arguments", () => {
        expect(detectCompletion("text \\sec")).toEqual({ kind: "command", from: 5, prefix: "sec" });
        expect(detectCompletion("a \\")).toEqual({ kind: "command", from: 2, prefix: "" });
        expect(detectCompletion("a \\\\")).toBeNull();
        expect(detectCompletion("\\cite{a} more")).toBeNull();
        expect(detectCompletion("\\textbf{x")).toBeNull();
    });

    it("turns our templates into Monaco snippets: numbered fields, the last empty one as the final cursor, LaTeX escaped", () => {
        expect(toMonacoSnippet("\\section{${title}}")).toBe("\\\\section{${1:title}\\}");
        expect(toMonacoSnippet("\\frac{${}}{${}}")).toBe("\\\\frac{$1\\}{$0\\}");
        expect(toMonacoSnippet("a \\\\ $x$")).toBe("a \\\\\\\\ \\$x\\$");
    });

    it("completes an environment name with its body and the matching \\end", () => {
        const itemize = ENVIRONMENTS.find((e) => e.name === "itemize")!;
        expect(environmentTemplate(itemize)).toBe("itemize}\n\t\\item ${}\n\\end{itemize}");
        expect(toMonacoSnippet(environmentTemplate(itemize))).toBe("itemize\\}\n\t\\\\item $0\n\\\\end{itemize\\}");
    });
});
