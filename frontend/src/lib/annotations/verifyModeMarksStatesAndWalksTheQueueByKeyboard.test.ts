import { describe, expect, it } from "vitest";
import { checkState, highlightLines, hoverMarkdown, keyAction, markerState, matchesFilter, mostUrgent, nextAfter, progress } from "./review";
import type { Claim, VerifyItem } from "./types";

const claim = (over: Partial<Claim> = {}): Claim => ({
    id: "c1", anchor: { id: "a", file_id: "f", path: "main.tex", start: 0, end: 5, quote: "Hello", state: "ok", confidence: 1, rel_start: null, rel_end: null },
    kind: "citation", cite_keys: ["k"], status: "unchecked", verdict: null, note: "", evidence: [], updated_at: "",
    review: { state: "unverified", status: "unverified", note: "", by: null, at: null }, check: null, ...over,
});
const item = (over: Partial<Claim> = {}): VerifyItem => ({ ...claim(over), type: "claim", context: null });
const check = (verdict: "supports" | "partly" | "does_not_support", stale = false) =>
    ({ verdict, decisive: null, items: [], added: [], checked_at: null, stale });

describe("review markers", () => {
    it("lets a person's decision win and flags unverified claims the checker doubts", () => {
        expect(markerState(claim())).toBe("unverified");
        expect(markerState(claim({ check: check("does_not_support") }))).toBe("disagrees");
        expect(markerState(claim({ check: check("does_not_support", true) }))).toBe("unverified");
        expect(markerState(claim({ review: { state: "verified", status: "verified", note: "", by: null, at: null }, check: check("partly") }))).toBe("verified");
        expect(markerState(claim({ review: { state: "verified", status: "changed", note: "", by: null, at: null } }))).toBe("changed");
        expect(mostUrgent(["verified", "changed", "unverified"])).toBe("changed");
        expect(checkState(claim())).toBe("pending");
        expect(checkState(claim({ check: check("supports", true) }))).toBe("rechecking");
    });

    it("writes a hover with the state, evidence and links only people may use", () => {
        const t = (k: string) => k;
        const md = hoverMarkdown(claim({ evidence: [{ paper_id: "p", paper_ref: "arxiv:1", title: "A [paper]", item_key: "s:1", kind: "sentence", text: null, locator: null, file_id: null }] }), t, true);
        expect(md).toContain("annotations.verification.marker.unverified");
        expect(md).toContain("A \\[paper\\]");
        expect(md).toContain("command:sqa.claim.verify?");
        expect(hoverMarkdown(claim(), t, false)).not.toContain("sqa.claim.verify");
    });
});

describe("the Verify mode", () => {
    it("filters like the server and counts progress", () => {
        const verified = item({ id: "v", review: { state: "verified", status: "verified", note: "", by: null, at: null } });
        const open = item({ id: "o" });
        expect(matchesFilter(open, "open")).toBe(true);
        expect(matchesFilter(verified, "open")).toBe(false);
        expect(matchesFilter(open, "unsupported")).toBe(true);
        expect(progress({ counts: { done: 1, claims: 4 } as never })).toEqual({ done: 1, total: 4, pct: 25 });
    });

    it("maps keys to actions and moves on to the next item still listed", () => {
        expect(keyAction({ key: "V", ctrlKey: false, metaKey: false, altKey: false })).toBe("verify");
        expect(keyAction({ key: "ArrowRight", ctrlKey: false, metaKey: false, altKey: false })).toBe("next");
        expect(keyAction({ key: "r", ctrlKey: true, metaKey: false, altKey: false })).toBeNull();
        const items = [item({ id: "a" }), item({ id: "b" }), item({ id: "c" })];
        expect(nextAfter(items, 0, (i) => i.id !== "b")).toBe(2);
        expect(nextAfter(items, 2, (i) => i.id === "a")).toBe(0);
    });

    it("marks the sentence inside its context lines", () => {
        const out = highlightLines({ line: 2, lines: [{ no: 1, text: "Intro." }, { no: 2, text: "See Foo et al. here" }, { no: 3, text: "and there." }] }, "Foo et al. here\nand");
        expect(out[0].parts).toEqual([{ text: "Intro.", hit: false }]);
        expect(out[1].parts).toEqual([{ text: "See ", hit: false }, { text: "Foo et al. here", hit: true }]);
        expect(out[2].parts).toEqual([{ text: "and", hit: true }, { text: " there.", hit: false }]);
    });
});
