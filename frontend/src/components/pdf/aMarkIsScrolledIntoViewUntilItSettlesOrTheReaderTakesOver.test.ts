import { describe, expect, it } from "vitest";
import { READER_GRACE_MS } from "./mark";
import { createReveal, isScrollKey, SETTLE_CHECKS_MS, type RevealGoal } from "./reveal";

/** A scroller 500 px high and a clock under the test's control. */
function harness() {
    let now = 10_000;
    let top = 0;
    const timers: { at: number; fn: () => void }[] = [];
    const scrolls: number[] = [];
    const reveal = createReveal({
        scrollTop: () => top,
        viewHeight: () => 500,
        scrollTo: (t) => {
            top = t;
            scrolls.push(t);
        },
        now: () => now,
        later: (fn, ms) => void timers.push({ at: now + ms, fn }),
    });
    const advance = (ms: number) => {
        now += ms;
        for (const t of timers.filter((x) => x.at <= now)) {
            timers.splice(timers.indexOf(t), 1);
            t.fn();
        }
    };
    return { reveal, scrolls, advance, scrollTop: () => top, setTop: (t: number) => (top = t) };
}

/** A goal whose place the test moves (a page's real size arriving, its mark painted). */
function goal(key: string, at: number) {
    const g = { at, located: true };
    const out: RevealGoal & { g: typeof g } = { key, g, locate: () => (g.located ? { top: g.at, bottom: g.at + 20 } : null) };
    return out;
}

const inView = (top: number, at: number) => at >= top && at + 20 <= top + 500;

describe("revealing a mark in the PDF", () => {
    it("waits until the document is ready, then scrolls to the mark once per key", () => {
        const h = harness();
        const m = goal("mark:1", 5000);
        h.reveal.request(m, false);
        expect(h.scrolls).toEqual([]);
        h.reveal.request(m, true);
        expect(inView(h.scrollTop(), 5000)).toBe(true);
        h.setTop(0);
        h.reveal.request(goal("mark:1", 5000), true);
        expect(h.scrollTop()).toBe(0); // the same mark again: left where the reader is
        h.reveal.request(goal("mark:2", 9000), true);
        expect(inView(h.scrollTop(), 9000)).toBe(true);
    });

    it("follows the mark while the layout settles: guessed page sizes first, real ones later", () => {
        const h = harness();
        const m = goal("mark:1", 5000);
        h.reveal.request(m, true);
        expect(h.reveal.settling()).toBe(true);
        m.g.at = 7400; // pages above got their own (taller) size
        h.reveal.layoutChanged();
        expect(inView(h.scrollTop(), 7400)).toBe(true);
        m.g.at = 7600; // its painted boxes, a little lower than the SyncTeX ones
        h.advance(SETTLE_CHECKS_MS[0]);
        expect(inView(h.scrollTop(), 7600)).toBe(true);
        h.advance(SETTLE_CHECKS_MS[SETTLE_CHECKS_MS.length - 1]);
        expect(h.reveal.settling()).toBe(false);
        m.g.at = 20_000;
        h.reveal.layoutChanged(); // settled: a later shift is the reader's business
        expect(inView(h.scrollTop(), 7600)).toBe(true);
    });

    it("locates a mark that has no place yet on a later check (its page not laid out)", () => {
        const h = harness();
        const m = goal("focus:3", 3000);
        m.g.located = false;
        h.reveal.request(m, true);
        expect(h.scrolls).toEqual([]);
        m.g.located = true;
        h.advance(SETTLE_CHECKS_MS[0]);
        expect(inView(h.scrollTop(), 3000)).toBe(true);
    });

    it("stops when the reader scrolls, and leaves a mark asked for while the reader is busy", () => {
        const h = harness();
        const m = goal("mark:1", 5000);
        h.reveal.request(m, true);
        h.reveal.reader();
        h.setTop(100);
        m.g.at = 8000;
        h.reveal.layoutChanged();
        h.advance(2000);
        expect(h.scrollTop()).toBe(100);
        h.reveal.reader();
        h.advance(READER_GRACE_MS / 2);
        h.reveal.request(goal("mark:2", 9000), true);
        expect(h.scrollTop()).toBe(100);
    });

    it("counts scroll keys as the reader's, not Verify's queue keys", () => {
        for (const key of ["v", "r", "s", "ArrowLeft", "ArrowRight", "j", "k"]) expect(isScrollKey({ key })).toBe(false);
        for (const key of ["ArrowDown", "PageDown", "Home", "End", " "]) expect(isScrollKey({ key })).toBe(true);
    });

    it("checks the mark again after a rebuild unless the reader moved since", () => {
        const h = harness();
        const m = goal("mark:1", 5000);
        h.reveal.request(m, true);
        h.advance(2000);
        h.setTop(0); // the rebuilt document restores an older place
        h.reveal.documentChanged();
        h.reveal.request(m, true);
        expect(inView(h.scrollTop(), 5000)).toBe(true);
        h.advance(2000);
        h.reveal.reader();
        h.setTop(0);
        h.advance(2000);
        h.reveal.documentChanged();
        h.reveal.request(m, true);
        expect(h.scrollTop()).toBe(0);
    });
});
