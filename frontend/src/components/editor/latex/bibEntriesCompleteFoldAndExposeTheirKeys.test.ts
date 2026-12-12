import { describe, expect, it } from "vitest";

import { bibEntryEnd, bibKeysInLine, bibTypeTemplate, detectBibCompletion } from "./bib";
import { BIB_TYPES } from "./data/bibtex";
import { toMonacoSnippet } from "./snippet";

const BIB = String.raw`@Article{vaswani2017,
  title  = "Attention {Is} All You Need",
}`;

describe("BibTeX editing", () => {
    it("finds the delimiter closing an entry, also with parentheses", () => {
        const open = BIB.indexOf("{vaswani");
        expect(BIB.slice(bibEntryEnd(BIB, open))).toBe("}");
        expect(bibEntryEnd("@misc(a, title={x)y})", 5)).toBe(20);
        expect(bibEntryEnd("@misc{a, title={x}", 5)).toBe(-1);
    });

    it("locates entry keys on a line but not @string or @comment heads", () => {
        expect(bibKeysInLine("@Article{vaswani2017,", 100)).toEqual([{ type: "article", key: "vaswani2017", from: 109, to: 120 }]);
        expect(bibKeysInLine("@string{acl = x}")).toEqual([]);
    });

    it("completes entry types after @ and field names at the top level of an entry only", () => {
        expect(detectBibCompletion("x\n@art")).toEqual({ kind: "type", from: 2, prefix: "art" });
        expect(detectBibCompletion("@article{k,\n  au")).toMatchObject({ kind: "field", prefix: "au" });
        expect(detectBibCompletion("@article{k, title = {x}, jo")).toMatchObject({ kind: "field", prefix: "jo" });
        expect(detectBibCompletion("@article{k,\n  title = {A, wo")).toBeNull();
        expect(detectBibCompletion('@article{k,\n  title = "A, wo')).toBeNull();
        expect(detectBibCompletion("@article{k, title={x}}\nau")).toBeNull();
    });

    it("inserts an entry type with its required fields as a snippet", () => {
        const article = BIB_TYPES.find((e) => e.name === "article")!;
        expect(toMonacoSnippet(bibTypeTemplate(article))).toBe(
            "@article{${1:key},\n  author = {$2\\},\n  title = {$3\\},\n  journal = {$4\\},\n  year = {$0\\},\n\\}",
        );
    });
});
