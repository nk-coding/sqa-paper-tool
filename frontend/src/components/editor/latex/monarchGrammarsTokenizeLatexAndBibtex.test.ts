import { describe, expect, it } from "vitest";
import { compile } from "monaco-editor/editor/standalone/common/monarch/monarchCompile.js";
import { MonarchTokenizer } from "monaco-editor/editor/standalone/common/monarch/monarchLexer.js";

import { bibtexGrammar, latexGrammar } from "./grammar";

/**
 * Monaco's own Monarch compiler and lexer without the editor around them (the full
 * `editor.api` is too heavy for jsdom): every line's tokens as [text, type] pairs.
 */
function tokenize(grammar: object, id: string, text: string): [string, string][] {
    const lexer = compile(id, grammar as never);
    const config = { getValue: () => 20_000, onDidChangeConfiguration: () => ({ dispose() {} }) };
    const codec = { languageIdCodec: { encodeLanguageId: () => 1 } };
    const Tokenizer = MonarchTokenizer as unknown as new (...args: unknown[]) => {
        getInitialState(): unknown;
        tokenize(line: string, eol: boolean, state: unknown): { tokens: { offset: number; type: string }[]; endState: unknown };
    };
    const tk = new Tokenizer(codec, {}, id, lexer, config);
    let state = tk.getInitialState();
    const out: [string, string][] = [];
    for (const line of text.split("\n")) {
        const r = tk.tokenize(line, true, state);
        r.tokens.forEach((t, i) => {
            const piece = line.slice(t.offset, r.tokens[i + 1]?.offset ?? line.length);
            if (piece.trim()) out.push([piece, t.type.replace(/\.(latex|bibtex)$/, "")]);
        });
        state = r.endState;
    }
    return out;
}

const latex = (text: string) => tokenize(latexGrammar, "latex", text);
const ofType = (tokens: [string, string][], type: string) => tokens.filter(([, t]) => t === type).map(([s]) => s);

describe("LaTeX Monarch grammar", () => {
    it("marks commands, comments (not escaped percent signs) and environment names", () => {
        const t = latex(String.raw`\begin{itemize} 50\% done % a note
\item \textbf{x}
\end{itemize}`);
        expect(ofType(t, "comment")).toEqual(["% a note"]);
        expect(ofType(t, "tag")).toEqual(["itemize", "itemize"]);
        expect(ofType(t, "keyword")).toEqual(["\\begin", "\\item", "\\textbf", "\\end"]);
        expect(ofType(t, "keyword.escape")).toEqual(["\\%"]);
    });

    it("emphasises sectioning and its title, including math in the title", () => {
        const t = latex(String.raw`\section*[short]{Model \emph{design} for $\alpha$} text`);
        expect(t[0]).toEqual(["\\section*", "keyword.section"]);
        expect(ofType(t, "type.heading")).toEqual(["Model ", "design", " for "]);
        expect(ofType(t, "keyword.math")).toEqual(["\\alpha"]);
        expect(t[t.length - 1]).toEqual([" text", ""]);
    });

    it("colours inline and display math across lines, and math environments up to their own \\end", () => {
        const t = latex(String.raw`a $x^2$ b \[ y \] c
\begin{align*}
  z &= \frac{1}{2} \label{eq:z}
  \begin{aligned} q \end{aligned}
\end{align*}
after`);
        expect(ofType(t, "math")).toEqual(expect.arrayContaining(["x^2", " y ", "1", "2"]));
        expect(ofType(t, "variable.key")).toEqual(["eq:z"]);
        expect(ofType(t, "keyword.math")).toEqual(expect.arrayContaining(["\\frac", "\\begin", "\\end"]));
        expect(ofType(t, "tag")).toEqual(["align*", "align*"]);
        expect(t[t.length - 1]).toEqual(["after", ""]);
    });

    it("keeps \\verb and verbatim environments raw", () => {
        const t = latex(String.raw`\verb|\textbf{%}| and
\begin{verbatim}
$not math$ \end{itemize} % no comment
\end{verbatim}
x`);
        expect(ofType(t, "string.verbatim").join("")).toContain("\\textbf{%}|");
        expect(ofType(t, "string.verbatim").join("")).toContain("$not math$");
        expect(ofType(t, "comment")).toEqual([]);
        expect(t[t.length - 1]).toEqual(["x", ""]);
    });

    it("marks citation keys, labels and file paths in their arguments", () => {
        const t = latex(String.raw`\citep[p.~4]{vaswani2017, devlin} \cref{fig:a} \includegraphics[width=3cm]{img/a.png}`);
        expect(ofType(t, "variable.key")).toEqual(["vaswani2017", " devlin", "fig:a"]);
        expect(ofType(t, "string.path")).toEqual(["img/a.png"]);
        expect(ofType(t, "attribute.value")).toEqual(["p.~4", "width=3cm"]);
    });
});

describe("BibTeX Monarch grammar", () => {
    const BIB = String.raw`Text before entries is ignored.
@string{acl = "Proc. of ACL"}
@comment{ a {nested} note }
@Article{vaswani2017,
  author = {Vaswani, Ashish and {Google Brain}},
  title  = "Attention {Is} All You Need",
  year   = 2017,
  booktitle = acl # " 2017",
}
after`;
    const t = tokenize(bibtexGrammar, "bibtex", BIB);

    it("treats text outside entries and @comment bodies as comments", () => {
        expect(ofType(t, "comment").join("")).toContain("Text before entries is ignored.");
        expect(ofType(t, "comment").join("")).toContain("a {nested} note");
        expect(t[t.length - 1]).toEqual(["after", "comment"]);
    });

    it("marks entry types, the key, field names, values, numbers and @string references", () => {
        expect(ofType(t, "keyword")).toEqual(["@string", "@comment", "@Article"]);
        expect(ofType(t, "type.key")).toEqual(["vaswani2017"]);
        expect(ofType(t, "attribute.name")).toEqual(["acl", "author", "title", "year", "booktitle"]);
        expect(ofType(t, "attribute.value").join("")).toContain("Vaswani, Ashish and");
        expect(ofType(t, "number")).toEqual(["2017"]);
        expect(ofType(t, "variable")).toEqual(["acl"]);
    });
});
