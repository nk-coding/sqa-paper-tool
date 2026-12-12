import { afterEach, describe, expect, it, vi } from "vitest";
import { nextTick } from "vue";
import { mount, type VueWrapper } from "@vue/test-utils";
import { createI18n } from "vue-i18n";
import type { VerifyItem, VerifyQueue } from "@/lib/annotations/types";
import { createQueueUpdater, eventItem, mergeQueue } from "@/lib/annotations/verifyQueueUpdates";
import { rowWindow, scrollForRow } from "@/lib/rowWindow";
import QueueList from "./QueueList.vue";

const claim = (n: number, status = "unverified"): VerifyItem =>
    ({
        id: `c${n}`, type: "claim", anchor: { path: "main.tex", quote: `Sentence ${n}.` }, context: { line: n + 1, end_line: n + 1, lines: [] },
        evidence: [], review: { status }, check: null,
    }) as unknown as VerifyItem;
const queueOf = (items: VerifyItem[]): VerifyQueue => ({ items, counts: { all: items.length } as VerifyQueue["counts"], filter: "all" });

let wrapper: VueWrapper | null = null;
afterEach(() => {
    wrapper?.unmount();
    wrapper = null;
    vi.useRealTimers();
});

describe("the Verify queue list", () => {
    it("renders only the rows in view; its padding keeps the height of the whole queue", async () => {
        const items = Array.from({ length: 1000 }, (_, n) => claim(n));
        wrapper = mount(QueueList, {
            props: { items, currentId: "c0" },
            global: { plugins: [createI18n({ legacy: false, locale: "en", missingWarn: false, fallbackWarn: false })] },
            attachTo: document.body,
        });
        const rows = wrapper.findAll("[data-verify-row]");
        expect(rows.length).toBeGreaterThan(5);
        expect(rows.length).toBeLessThan(40);
        const [above, below] = wrapper.findAll("[data-queue-spacer]").map((w) => parseFloat((w.element as HTMLElement).style.height));
        const pitch = parseFloat((wrapper.find("li:not([data-queue-spacer])").element as HTMLElement).style.height);
        const total = above + below + rows.length * pitch;
        expect(total).toBe(1000 * pitch);

        // The current item far down: scrolled to by its index, and rendered.
        await wrapper.setProps({ currentId: "c900" });
        await nextTick();
        expect(wrapper.find("[data-verify-row='c900']").exists()).toBe(true);
        expect(wrapper.find("[data-verify-row='c0']").exists()).toBe(false);
    });

    it("windows by a fixed row height", () => {
        expect(rowWindow(1000, 50, 0, 500, 5)).toEqual({ from: 0, to: 15, before: 0, after: 985 * 50 });
        expect(rowWindow(1000, 50, 25_000, 500, 5)).toMatchObject({ from: 495, to: 515 });
        expect(scrollForRow(900, 50, 0, 500)).toBe(900 * 50 + 50 - 500);
        expect(scrollForRow(3, 50, 0, 500)).toBeNull();
    });
});

describe("updating the queue from events", () => {
    const queue = queueOf([claim(1), claim(2), claim(3)]);

    it("replaces the named items in place and drops the ones that are gone", () => {
        const fresh = queueOf([claim(2, "verified")]);
        fresh.counts.all = 2;
        const merged = mergeQueue(queue, new Set(["c2", "c3"]), fresh)!;
        expect(merged.items.map((i) => [i.id, i.type === "claim" && i.review?.status])).toEqual([["c1", "unverified"], ["c2", "verified"]]);
    });

    it("reloads for a new item or counts that no longer add up", () => {
        expect(mergeQueue(queue, new Set(["c9"]), queueOf([claim(9)]))).toBeNull();
        const covered = queueOf([claim(2)]);
        covered.counts.all = 2; // another item went away (a statement got covered)
        expect(mergeQueue(queue, new Set(["c2"]), covered)).toBeNull();
    });

    it("reads the item from the event and reloads for an event without one", () => {
        expect(eventItem({ claim_id: "c1", review: "verified" })).toBe("c1");
        expect(eventItem({ statement_id: "s1" })).toBe("s1");
        expect(eventItem({ claim_id: "*" })).toBeNull();
        expect(eventItem({})).toBeNull();
    });

    it("collects a burst of events into one request, and never waits longer than the cap", async () => {
        vi.useFakeTimers();
        const update = vi.fn(async (_ids: Set<string>) => true);
        const reload = vi.fn(async () => undefined);
        const u = createQueueUpdater({ reload, update }, 250, 1000);
        for (let i = 0; i < 20; i++) {
            u.note(`c${i % 4}`);
            await vi.advanceTimersByTimeAsync(100); // a steady burst: the debounce alone would never fire
        }
        expect(update).toHaveBeenCalled();
        expect(update.mock.calls.length).toBeLessThanOrEqual(3);
        expect(update.mock.calls[0][0]).toEqual(new Set(["c0", "c1", "c2", "c3"]));
        expect(reload).not.toHaveBeenCalled();
        u.note(null);
        await vi.advanceTimersByTimeAsync(300);
        expect(reload).toHaveBeenCalledTimes(1);
        update.mockResolvedValueOnce(false); // could not merge: reload instead
        u.note("c1");
        await vi.advanceTimersByTimeAsync(300);
        expect(reload).toHaveBeenCalledTimes(2);
        u.stop();
    });
});
