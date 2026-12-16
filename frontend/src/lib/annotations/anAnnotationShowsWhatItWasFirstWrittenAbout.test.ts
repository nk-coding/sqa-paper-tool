import { describe, expect, it } from "vitest";
import { createPinia, setActivePinia } from "pinia";
import { originChange, originView } from "./origin";
import { useAnnotationsStore } from "./store";
import type { Anchor } from "./types";

const anchor = (over: Partial<Anchor>): Anchor => ({
    id: "a", file_id: "f", path: "main.tex", start: 0, end: 5, quote: "rare facts", state: "ok", confidence: 1,
    rel_start: null, rel_end: null, original_quote: "rare facts", original_path: "main.tex", ...over,
});

describe("an annotation shows what it was first written about", () => {
    it("says nothing while the passage reads as it did (whitespace aside)", () => {
        expect(originChange(anchor({ quote: "rare\n  facts" }))).toBeNull();
        expect(originChange(anchor({ original_quote: undefined }))).toBeNull();
    });
    it("tells changed words, a move to another file and a deleted passage apart", () => {
        expect(originChange(anchor({ quote: "very rare facts" }))).toBe("changed");
        expect(originChange(anchor({ path: "intro.tex" }))).toBe("moved");
        expect(originChange(anchor({ state: "orphaned" }))).toBe("gone");
    });
    it("shows the snapshot as one text with the passage marked by offsets and lines", () => {
        const view = originView({ first_line: 1, before: "one\ntwo ", passage: "rare\nfacts", after: " here\nend" });
        expect(view.text).toBe("one\ntwo rare\nfacts here\nend");
        expect(view.text.slice(view.mark.start, view.mark.end)).toBe("rare\nfacts");
        expect(view.lines).toEqual({ start: 2, end: 3 });
    });
    it("compares with the text an open editor shows now, not the quote of the last reload", () => {
        setActivePinia(createPinia());
        const store = useAnnotationsStore();
        expect(store.liveQuote("t1")).toBeNull();
        const text = "How much sdf coverage do";
        store.setLive("f1", [{ kind: "thread", id: "t1", from: 0, to: text.length }], (from, to) => text.slice(from, to));
        expect(store.liveQuote("t1")).toBe(text);
        expect(originChange(anchor({ original_quote: "How much coverage do", quote: store.liveQuote("t1")! }))).toBe("changed");
    });
});
