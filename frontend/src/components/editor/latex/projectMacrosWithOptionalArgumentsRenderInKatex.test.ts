import katex from "katex";
import { describe, expect, it } from "vitest";

import { extractStructure } from "./extract";
import { katexMacros, macrosKey, substituteArgs } from "./macros";

const SRC = String.raw`\newcommand{\vect}[2][x]{#1_{#2}}
\newcommand\R{\mathbb{R}}
\renewcommand{\second}[2]{#2}
\def\half{\frac{1}{2}}
\def\pair#1#2{(#1, #2)}
\DeclareMathOperator*{\argmax}{arg\,max}
`;

/** The MathML annotation-free text KaTeX produced (identifiers, numbers, operators). */
function mathText(tex: string, macros = katexMacros(extractStructure(SRC).macros)): string {
    const html = katex.renderToString(tex, { throwOnError: true, output: "mathml", macros: { ...macros } });
    return html.replace(/<annotation[^>]*>.*?<\/annotation>/s, "").replace(/<[^>]+>/g, "");
}

describe("Project macros for KaTeX", () => {
    it("reads \\newcommand parameters, the optional default, and simple \\def macros", () => {
        expect(extractStructure(SRC).macros).toEqual([
            { name: "\\vect", body: "#1_{#2}", nargs: 2, optional: "x" },
            { name: "\\R", body: "\\mathbb{R}" },
            { name: "\\second", body: "#2", nargs: 2 },
            { name: "\\half", body: "\\frac{1}{2}" },
            { name: "\\pair", body: "(#1, #2)", nargs: 2 },
            { name: "\\argmax", body: "\\operatorname*{arg\\,max}" },
        ]);
    });

    it("uses the default when the optional argument is left out and the given one otherwise", () => {
        expect(mathText(String.raw`\vect{i}`)).toBe("xi");
        expect(mathText(String.raw`\vect[y]{j}`)).toBe("yj");
        expect(mathText(String.raw`\vect [\alpha]{k}`)).toBe("αk");
    });

    it("expands \\def macros with and without parameters", () => {
        expect(mathText(String.raw`\half`)).toBe("12");
        expect(mathText(String.raw`\pair{a}{b}`)).toBe("(a,b)");
    });

    it("consumes every declared parameter even when the body skips one", () => {
        expect(mathText(String.raw`\second{a}{b}c`)).toBe("bc");
    });

    it("keeps plain definitions as strings KaTeX expands itself", () => {
        const macros = katexMacros(extractStructure(SRC).macros);
        expect(macros["\\R"]).toBe("\\mathbb{R}");
        expect(typeof macros["\\vect"]).toBe("function");
        expect(macros["\\pair"]).toBe("(#1, #2)");
    });

    it("substitutes arguments like TeX and keys the table by every definition detail", () => {
        expect(substituteArgs("#1^{#2}##", ["a", "b"])).toBe("a^{b}##");
        const a = macrosKey([{ name: "\\v", body: "#1", nargs: 1, optional: "x" }]);
        const b = macrosKey([{ name: "\\v", body: "#1", nargs: 1, optional: "y" }]);
        expect(a).not.toBe(b);
    });
});
