import { beforeEach, describe, expect, it, vi } from "vitest";
import { createPinia, setActivePinia } from "pinia";
import type { AnnotationsApi } from "./api";
import { reviewMargin } from "./margin";
import { useAnnotationsStore, type AttachSource } from "./store";

function fakeSource() {
    const handlers = new Map<string, () => void>();
    const src: AttachSource = {
        projectId: "p1",
        shareToken: null,
        guestName: { value: null },
        onEvent: (type, fn) => {
            handlers.set(type, () => fn({ type, data: {} }));
            return () => handlers.delete(type);
        },
    };
    return { src, handlers };
}

function fakeApi() {
    return {
        threads: { list: vi.fn().mockResolvedValue([{ id: "t1" }]) },
        claims: { list: vi.fn().mockResolvedValue([]) },
        suggestions: {
            list: vi.fn().mockResolvedValue([{ id: "s1", status: "pending" }]),
            accept: vi.fn().mockRejectedValue(new Error("stale")),
            reject: vi.fn().mockResolvedValue({}),
        },
    } as unknown as AnnotationsApi;
}

const flush = () => new Promise((r) => setTimeout(r, 0));

describe("annotations store", () => {
    beforeEach(() => setActivePinia(createPinia()));

    it("loads on attach, reloads on project events and lets go when the last user detaches", async () => {
        vi.useFakeTimers();
        const store = useAnnotationsStore();
        const { src, handlers } = fakeSource();
        const api = fakeApi();
        const a = store.attach(src, api);
        const b = store.attach(src, api);
        await vi.runAllTimersAsync();
        expect(store.threads).toEqual([{ id: "t1" }]);
        expect(store.pending.map((s) => s.id)).toEqual(["s1"]);
        handlers.get("comments")!();
        handlers.get("comments")!();
        await vi.runAllTimersAsync();
        expect(api.threads.list).toHaveBeenCalledTimes(2);
        a();
        a();
        expect(handlers.size).toBe(3);
        b();
        expect(handlers.size).toBe(0);
        expect(store.projectId).toBeNull();
        vi.useRealTimers();
    });

    it("focusing an item from the text opens the review margin; so does a draft", () => {
        const store = useAnnotationsStore();
        reviewMargin.open = false;
        store.focusItem("thread", "t1", false);
        expect(reviewMargin.open).toBe(false);
        store.focusItem("claim", "c1");
        expect(store.focus).toMatchObject({ kind: "claim", id: "c1" });
        expect(reviewMargin.open).toBe(true);
        reviewMargin.open = false;
        store.startDraft({ kind: "suggest", quote: "q", path: "a.tex", range: { file_id: "f", start: 0, end: 1 } });
        expect(reviewMargin.open).toBe(true);
        store.clearFocus();
        expect(store.focus).toBeNull();
    });

    it("reports a failed accept and refreshes the list anyway", async () => {
        const store = useAnnotationsStore();
        const api = fakeApi();
        store.attach(fakeSource().src, api);
        await flush();
        expect(await store.decide("s1", "accept")).toBe(false);
        expect(store.error).toBe("stale");
        expect(api.suggestions.list).toHaveBeenCalledTimes(2);
    });

    it("remembers where editors draw annotations", () => {
        const store = useAnnotationsStore();
        store.setLive("f1", [{ kind: "thread", id: "t1", from: 3, to: 9 }]);
        expect(store.liveRange("t1")).toEqual({ from: 3, to: 9 });
        expect(store.liveRange("nope")).toBeNull();
    });
});
