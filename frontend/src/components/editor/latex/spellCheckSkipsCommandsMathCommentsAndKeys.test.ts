import { describe, expect, it } from "vitest";

import { spellExclusions, spellWords } from "./spellText";

/** The text the spell checker still sees, excluded ranges replaced by `·`. */
function prose(text: string): string {
    let out = "";
    let at = 0;
    for (const [from, to] of spellExclusions(text)) {
        out += `${text.slice(at, from)}·`;
        at = to;
    }
    return out + text.slice(at);
}

describe("Spell check exclusions", () => {
    it("skips command names but keeps the prose in formatting arguments", () => {
        expect(prose(String.raw`\section{Intro} Some \textbf{bold} wrd.`)).toBe("·{Intro} Some ·{bold} wrd.");
    });

    it("skips the arguments of citations, references, labels and environment names", () => {
        expect(prose(String.raw`As \citep[p.~3]{vaswani2017,devlin} said, see \cref{fig:arch}.`)).toBe("As · said, see ·.");
        expect(prose(String.raw`\label{sec:intro}Text`)).toBe("·Text");
        expect(prose(String.raw`\begin{itemize}[nosep]` + "\n\\item One\n\\end{itemize}")).toBe("·\n· One\n·");
        expect(prose(String.raw`\begin{tabular}{lcr} a & b \end{tabular}`)).toBe("· a & b ·");
    });

    it("skips inline and display math, math environments and comments", () => {
        expect(prose("Let $x_i$ and \\(y\\) be $$z$$ or \\[w\\] ok")).toBe("Let · and · be · or · ok");
        expect(prose("A\n\\begin{equation}\n  E = mc^2\n\\end{equation}\nB")).toBe("A\n·\nB");
        expect(prose("Text % a comment wiht typos\nnext")).toBe("Text ·\nnext");
    });

    it("skips escapes, \\verb, verbatim environments and only the URL of \\href", () => {
        expect(prose(String.raw`50\% of \verb|kode| and \href{https://x.org}{the site}`)).toBe("50· of · and ·{the site}");
        expect(prose("\\begin{verbatim}\nraw txt\n\\end{verbatim}\nok")).toBe("·\nok");
        expect(prose(String.raw`\def\half{\frac{1}{2}} and \def\pair#1#2{(#1, #2)} ok`)).toBe("· and · ok");
    });

    it("offsets the ranges by the chunk start", () => {
        expect(spellExclusions("a \\ref{x}", 10)).toEqual([[12, 19]]);
    });

    it("sends prose words only, without acronyms, camel case, accent fragments or excluded ranges", () => {
        const text = String.raw`The modle of M\"uller and M{\"u}ller uses BERT, iPhone and GPUs; the authors' wrk \cite{wrng} $\mathrm{xx}$ % cmnt
\begin{verbatim}
vrb
\end{verbatim}
Größe d'être`;
        expect(spellWords(text).map((w) => w.word)).toEqual(["The", "modle", "of", "and", "uses", "and", "the", "authors", "wrk", "Größe", "d'être"]);
        const w = spellWords("a modle")[0];
        expect([w.from, w.to]).toEqual([2, 7]);
        expect(spellWords("one two three", [[4, 7]]).map((x) => x.word)).toEqual(["one", "three"]);
    });
});
