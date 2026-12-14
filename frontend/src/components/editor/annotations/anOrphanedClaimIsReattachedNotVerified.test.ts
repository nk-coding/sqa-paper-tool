import { beforeEach, describe, expect, it, vi } from "vitest";
import { nextTick } from "vue";
import { createPinia, setActivePinia } from "pinia";
import type { AnnotationsApi } from "@/lib/annotations/api";
import { canDecide, hoverMarkdown, markerState, matchesFilter, mostUrgent, queuePlace } from "@/lib/annotations/review";
import { useAnnotationsStore, type AttachSource } from "@/lib/annotations/store";
import type { Claim, VerifyItem } from "@/lib/annotations/types";
import { reattachInEditor } from "./reattachInEditor";

/** A verified claim whose sentence was deleted: the server derives the status `orphaned`. */
const orphan = (): Claim & VerifyItem => ({
    id: "c1", type: "claim", context: null,
    anchor: { id: "a", file_id: "f1", path: null, start: null, end: null, quote: "We reach 70.2.", state: "orphaned", confidence: 0, rel_start: null, rel_end: null },
    kind: "citation", cite_keys: ["k"], status: "supported", verdict: null, note: "", evidence: [], updated_at: "",
    review: { state: "verified", status: "orphaned", note: "", by: null, at: null }, check: null,
} as unknown as Claim & VerifyItem);
const t = (key: string) => key;

describe("an orphaned claim", () => {
    it("shows as text deleted, never as verified, and is listed only for re-attaching", () => {
        const item = orphan();
        expect(markerState(item)).toBe("orphaned");
        expect(mostUrgent(["verified", "orphaned", "unverified"])).toBe("orphaned");
        expect((["open", "orphaned", "verified", "unsupported", "disagrees", "all"] as const).filter((f) => matchesFilter(item, f)))
            .toEqual(["open", "orphaned", "all"]);
        expect(queuePlace(item, t)).toBe("annotations.verify.textDeleted");
    });

    it("cannot be verified or rejected, not even from the editor hover", () => {
        expect(canDecide(orphan())).toBe(false);
        expect(hoverMarkdown(orphan(), t, true)).not.toContain("sqa.claim.verify");
    });
});

describe("re-attaching from the Verify mode", () => {
    beforeEach(() => setActivePinia(createPinia()));

    it("keeps the store and the re-attach until the file's editor has placed its annotations", async () => {
        const src: AttachSource = { projectId: "p1", shareToken: null, guestName: { value: null }, onEvent: () => () => {} };
        const list = vi.fn().mockResolvedValue([]);
        const api = { threads: { list }, claims: { list }, suggestions: { list } } as unknown as AnnotationsApi;
        const store = useAnnotationsStore();
        const verifyView = store.attach(src, api);
        const r = { kind: "claim" as const, id: "c1", quote: "We reach 70.2.", path: "main.tex" };

        // The Verify view unmounts while switching to the editor; its file's editor attaches later.
        await reattachInEditor(store, src, "f1", async () => verifyView(), () => store.startReattach(r));
        expect(store.reattaching).toEqual(r);
        const editor = store.attach(src);
        store.setLive("f1", []);
        await nextTick();
        expect(store.reattaching).toEqual(r);
        editor();
        expect(store.reattaching).toBeNull(); // the hold was released once the editor had placed the file
    });
});
