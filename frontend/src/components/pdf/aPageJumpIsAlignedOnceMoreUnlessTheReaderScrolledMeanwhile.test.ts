import { describe, expect, it } from "vitest";
import { createReveal, JUMP_REALIGN_MS, type RevealGoal } from "./reveal";

/** A reveal over a 500 px scroller and a clock under the test's control. */
function harness() {
    let now = 10_000;
    const timers: { at: number; fn: () => void }[] = [];
    const reveal = createReveal({
        scrollTop: () => 0,
        viewHeight: () => 500,
        scrollTo: () => {},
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
    return { reveal, advance };
}

describe("a page jump is aligned once more unless the reader scrolled meanwhile", () => {
    it("puts the jumped-to page there again once the pages above it have their sizes", () => {
        const { reveal, advance } = harness();
        let realigned = 0;
        reveal.jumped(() => realigned++);
        advance(JUMP_REALIGN_MS - 1);
        expect(realigned).toBe(0);
        advance(1);
        expect(realigned).toBe(1);
    });

    it("leaves the reader where they scrolled to right after the document opened", () => {
        const { reveal, advance } = harness();
        let realigned = 0;
        reveal.jumped(() => realigned++);
        advance(50);
        reveal.reader();
        advance(JUMP_REALIGN_MS);
        expect(realigned).toBe(0);
    });

    it("does not undo a mark being brought into view", () => {
        const { reveal, advance } = harness();
        const goal: RevealGoal = { key: "m", locate: () => ({ top: 2000, bottom: 2020 }) };
        let realigned = 0;
        reveal.jumped(() => realigned++);
        reveal.request(goal, true);
        advance(JUMP_REALIGN_MS);
        expect(realigned).toBe(0);
    });
});
