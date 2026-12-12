import { describe, expect, it } from "vitest";
import { citeEdit, latexEscape, loadsCsquotes, MAX_QUOTE_CHARS, quoteEdit, quoteText } from "./citeDrop";

const apply = (text: string, e: { from: number; to: number; insert: string }) => text.slice(0, e.from) + e.insert + text.slice(e.to);

describe("a paper item dropped into a .tex file", () => {
    it("becomes \\cite{key} with a tie after a word, and spaces only where words would touch", () => {
        const text = "Transformers are fast. They scale.";
        const e = citeEdit(text, 21, "vaswani2017");
        expect(apply(text, e)).toBe("Transformers are fast~\\cite{vaswani2017}. They scale.");
        expect(apply(text, e).slice(e.citeStart, e.citeEnd)).toBe("\\cite{vaswani2017}");
        expect(citeEdit(text, 23, "k").insert).toBe("\\cite{k} ");
        expect(citeEdit("(", 1, "k").insert).toBe("\\cite{k}");
        expect(citeEdit("a,b", 2, "k").insert).toBe(" \\cite{k} ");
    });

    it("is appended to a \\cite right before the drop instead of nesting one", () => {
        const text = "fast~\\citep[p.~3]{a}  more";
        const e = citeEdit(text, 21, "b");
        expect(apply(text, e)).toBe("fast~\\citep[p.~3]{a,b}  more");
        expect(apply(text, e).slice(e.citeStart, e.citeEnd)).toBe("\\citep[p.~3]{a,b}");
    });

    it("is appended when it lands inside the braces, and a key already there changes nothing", () => {
        expect(apply("see \\cite{a, } now", citeEdit("see \\cite{a, } now", 13, "b"))).toBe("see \\cite{a, b} now");
        expect(apply("see \\cite{a} now", citeEdit("see \\cite{a} now", 11, "b"))).toBe("see \\cite{a,b} now");
        const same = citeEdit("see \\cite{a,b}", 14, "b");
        expect(same.insert).toBe("");
        expect([same.citeStart, same.citeEnd]).toEqual([4, 14]);
    });

    it("never joins a \\nocite or a cite on an earlier line", () => {
        expect(citeEdit("\\nocite{a} ", 11, "b").insert).toBe("\\cite{b}");
        expect(citeEdit("\\cite{a}\n", 9, "b").insert).toBe("\\cite{b}");
    });
});

describe("an Alt+drop quotation", () => {
    it("escapes LaTeX specials and collapses whitespace", () => {
        expect(latexEscape("50% of $x_1$ & {y}\n  ~a^b #1 \\")).toBe("50\\% of \\$x\\_1\\$ \\& \\{y\\} \\~{}a\\^{}b \\#1 \\textbackslash{}");
    });

    it("uses \\enquote with csquotes, else TeX quotes, followed by the cite", () => {
        expect(quoteEdit("As shown", 8, "k", "a  b", false).insert).toBe(" ``a b''~\\cite{k}");
        const e = quoteEdit("", 0, "k", "It works.", true);
        expect(e.insert).toBe("\\enquote{It works.}~\\cite{k}");
        expect(e.insert.slice(e.citeStart, e.citeEnd)).toBe("\\cite{k}");
        expect(e.spanStart).toBe(0);
    });

    it("is cut at a word boundary to the cap", () => {
        const long = quoteText("word ".repeat(200));
        expect(long.endsWith("~\\ldots{}")).toBe(true);
        expect(long.length).toBeLessThanOrEqual(MAX_QUOTE_CHARS + 10);
        expect(quoteText("short")).toBe("short");
    });

    it("detects csquotes in the preamble, not in a comment", () => {
        expect(loadsCsquotes("\\usepackage[autostyle]{babel, csquotes}")).toBe(true);
        expect(loadsCsquotes("\\RequirePackage{csquotes}")).toBe(true);
        expect(loadsCsquotes("% \\usepackage{csquotes}\n\\usepackage{amsmath}")).toBe(false);
    });
});
