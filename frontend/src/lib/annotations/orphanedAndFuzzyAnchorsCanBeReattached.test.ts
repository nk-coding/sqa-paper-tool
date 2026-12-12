import { beforeEach, describe, expect, it, vi } from "vitest";
import { createPinia, setActivePinia } from "pinia";
import type { AnnotationsApi } from "./api";
import { placementsFor } from "./ranges";
import { confidencePct, confirmBody, needsAttention } from "./reattach";
import { useAnnotationsStore, type AttachSource } from "./store";
import type { Anchor, Claim } from "./types";

const anchor = (over: Partial<Anchor> = {}): Anchor => ({
    id: "a", file_id: "f1", path: "main.tex", start: 10, end: 20, quote: "q", state: "ok", confidence: 1,
    rel_start: null, rel_end: null, ...over,
});

describe("anchors that need a person", () => {
    it("flags fuzzy and orphaned anchors, not ok ones", () => {
        expect([anchor(), anchor({ state: "fuzzy" }), anchor({ state: "orphaned" })].map(needsAttention)).toEqual([false, true, true]);
        expect(confidencePct(anchor({ state: "fuzzy", confidence: 0.734 }))).toBe(73);
    });
    it("confirms a fuzzy anchor where it was found, with its sticky positions", () => {
        expect(confirmBody(anchor({ state: "fuzzy", rel_start: "S", rel_end: "E" })))
            .toEqual({ file_id: "f1", start: 10, end: 20, rel_start: "S", rel_end: "E" });
        expect(confirmBody(anchor({ state: "fuzzy" }))).toEqual({ file_id: "f1", start: 10, end: 20 });
        expect(confirmBody(anchor())).toBeNull();
        expect(confirmBody(anchor({ state: "orphaned" }))).toBeNull();
    });
    it("marks fuzzy placements so the editor draws them dashed", () => {
        const claims = [
            { id: "c1", anchor: anchor({ state: "fuzzy" }), status: "unchecked" },
            { id: "c2", anchor: anchor({ start: 30, end: 35 }), status: "unchecked" },
        ] as unknown as Claim[];
        const placed = placementsFor("f1", { threads: [], claims, suggestions: [] }, () => null, 100);
        expect(placed.map((p) => [p.id, !!p.fuzzy])).toEqual([["c1", true], ["c2", false]]);
    });
});

describe("re-attach flow in the store", () => {
    beforeEach(() => setActivePinia(createPinia()));

    function setup() {
        const src: AttachSource = { projectId: "p1", shareToken: null, guestName: { value: null }, onEvent: () => () => {} };
        const api = {
            threads: { list: vi.fn().mockResolvedValue([]), reanchor: vi.fn().mockResolvedValue({}) },
            claims: { list: vi.fn().mockResolvedValue([]), reanchor: vi.fn().mockResolvedValue({}) },
            suggestions: { list: vi.fn().mockResolvedValue([]), reanchor: vi.fn().mockRejectedValue(new Error("gone")) },
        } as unknown as AnnotationsApi;
        const store = useAnnotationsStore();
        store.attach(src, api);
        return { store, api };
    }

    it("takes selections only while re-attaching and sends the picked range", async () => {
        const { store, api } = setup();
        const passage = { range: { file_id: "f1", start: 3, end: 9 }, quote: "new one", path: "main.tex" };
        store.pick(passage);
        expect(store.picked).toBeNull();
        store.startReattach({ kind: "claim", id: "c1", quote: "old", path: "main.tex" });
        expect(store.focus?.id).toBe("c1");
        store.pick(passage);
        expect(await store.confirmReattach()).toBe(true);
        expect(api.claims.reanchor).toHaveBeenCalledWith("c1", passage.range);
        expect(store.reattaching).toBeNull();
        expect(store.picked).toBeNull();
    });

    it("keeps the re-attach open when the server refuses, and confirms fuzzy positions in one call", async () => {
        const { store, api } = setup();
        store.startReattach({ kind: "suggestion", id: "s1", quote: "old", path: "main.tex" });
        store.pick({ range: { file_id: "f1", start: 0, end: 2 }, quote: "ab", path: "main.tex" });
        expect(await store.confirmReattach()).toBe(false);
        expect(store.reattaching?.id).toBe("s1");
        expect(store.error).toContain("gone");
        expect(await store.confirmPosition("thread", "t1", anchor({ state: "fuzzy" }))).toBe(true);
        expect(api.threads.reanchor).toHaveBeenCalledWith("t1", { file_id: "f1", start: 10, end: 20 });
        store.startDraft({ kind: "comment", range: { file_id: "f1", start: 0, end: 1 }, quote: "x", path: "main.tex" });
        expect(store.reattaching).toBeNull();
    });
});
