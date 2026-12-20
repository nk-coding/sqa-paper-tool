import { describe, expect, it } from "vitest";
import { MAX_TOKENS, clipContext, pairedChanges, textDiff, unchanged, type DiffOp } from "./diff";
import { diffLines, lineParts } from "@/lib/writing/diff";

/** The UI's one text diff (lib/text/diff.ts) marks only what changed: what both versions share stays
 *  unmarked, however long the text, and a replaced line marks only its changed words. */
const side = (ops: DiffOp[], drop: DiffOp["op"]) => ops.filter((o) => o.op !== drop).map((o) => o.text).join("");
const changed = (ops: DiffOp[]) => ops.filter((o) => o.op !== "same").map((o) => `${o.op}:${o.text}`);

describe("a text diff marks only what changed", () => {
    it("keeps shared words and marks the changed ones", () => {
        expect(textDiff("the quick fox", "the slow fox")).toEqual([
            { op: "same", text: "the " }, { op: "del", text: "quick" }, { op: "ins", text: "slow" }, { op: "same", text: " fox" },
        ]);
    });

    it("rebuilds both texts", () => {
        const ops = textDiff("a b c d", "a x c d e");
        expect(side(ops, "ins")).toBe("a b c d");
        expect(side(ops, "del")).toBe("a x c d e");
    });

    it("keeps a small edit small in a text far past the cap", () => {
        const long = "word ".repeat(MAX_TOKENS * 3);
        const ops = textDiff(`${long}old end.`, `${long}new end.`);
        expect(changed(ops)).toEqual(["del:old", "ins:new"]);
        expect(side(ops, "ins")).toBe(`${long}old end.`);
    });

    it("replaces the changed middle as a whole only when it is past the cap", () => {
        const a = Array.from({ length: MAX_TOKENS }, (_, i) => `a${i}`).join(" ");
        const b = Array.from({ length: MAX_TOKENS }, (_, i) => `b${i}`).join(" ");
        expect(textDiff(`keep ${a} keep`, `keep ${b} keep`).map((o) => o.op)).toEqual(["same", "del", "ins", "same"]);
    });

    it("marks a changed punctuation mark or LaTeX command, not the whole word around it", () => {
        expect(changed(textDiff("results, as shown", "results; as shown"))).toEqual(["del:,", "ins:;"]);
        expect(changed(textDiff("\\citep{smith2020} found", "\\citet{smith2020} found"))).toEqual(["del:\\citep", "ins:\\citet"]);
    });

    it("joins a rewritten phrase into one removal and one insertion", () => {
        expect(changed(textDiff("the quick brown fox", "the slow red fox"))).toEqual(["del:quick brown", "ins:slow red"]);
        expect(changed(textDiff("we use a big model", "they adopt a small network"))).toEqual([
            "del:we use a big model", "ins:they adopt a small network",
        ]);
    });

    it("can ignore a re-wrapped line", () => {
        expect(unchanged(textDiff("one two\nthree", "one two three", { ignoreWhitespace: true }))).toBe(true);
        expect(unchanged(textDiff("one two\nthree", "one two three"))).toBe(false);
    });

    it("cuts long unchanged context to the words next to the change", () => {
        const before = `${"lead ".repeat(30)}old${" tail".repeat(30)}`;
        const after = `${"lead ".repeat(30)}new${" tail".repeat(30)}`;
        const ops = clipContext(textDiff(before, after), 20);
        expect(ops[0].text.startsWith("… ")).toBe(true);
        expect(ops[0].text.length).toBeLessThan(30);
        expect(ops.at(-1)!.text.endsWith(" …")).toBe(true);
        expect(changed(ops)).toEqual(["del:old", "ins:new"]);
    });
});

describe("a replaced line marks only its changed words", () => {
    it("pairs a removed and an added line that are alike", () => {
        const parts = pairedChanges([
            { op: "same", text: "context" },
            { op: "del", text: "The tool checks every claim." },
            { op: "ins", text: "The tool checks each claim." },
        ]);
        expect(parts[0]).toBeNull();
        expect(changed(parts[1]!)).toEqual(["del:every"]);
        expect(changed(parts[2]!)).toEqual(["ins:each"]);
    });

    it("shows lines that have nothing in common whole", () => {
        expect(pairedChanges([{ op: "del", text: "alpha beta gamma" }, { op: "ins", text: "one two three" }])).toEqual([null, null]);
    });

    it("does so in the git history's unified diff", () => {
        const lines = diffLines("@@ -1,2 +1,2 @@\n same\n-We found 12 papers.\n+We found 14 papers.\n");
        const parts = lineParts(lines);
        expect(parts[1]).toBeNull();
        expect(changed(parts[2]!)).toEqual(["del:12"]);
        expect(changed(parts[3]!)).toEqual(["ins:14"]);
    });
});
