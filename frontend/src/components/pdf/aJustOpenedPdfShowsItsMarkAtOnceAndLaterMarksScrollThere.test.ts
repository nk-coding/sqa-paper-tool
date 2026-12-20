import { describe, expect, it } from "vitest";
import { createReveal, type RevealGoal } from "./reveal";

/** Switching Verify (or any pane) to the PDF opens it at the mark, without a visible scroll from the
 *  page's top; a later mark in the open PDF (the next claim) is scrolled to smoothly. PdfViewer passes
 *  `smooth` false for the first mark a document shows (`markShown`). */
function harness() {
    const calls: { top: number; smooth: boolean }[] = [];
    let top = 0;
    const reveal = createReveal({
        scrollTop: () => top,
        viewHeight: () => 500,
        scrollTo: (t, smooth) => {
            top = t;
            calls.push({ top: t, smooth });
        },
        now: () => 10_000,
        later: () => {},
    });
    return { reveal, calls };
}
const at = (key: string, y: number): RevealGoal => ({ key, locate: () => ({ top: y, bottom: y + 20 }) });

describe("a just-opened PDF shows its mark at once, and later marks scroll there", () => {
    it("puts the first mark in place without motion", () => {
        const { reveal, calls } = harness();
        reveal.request(at("first", 3000), true, false);
        expect(calls).toHaveLength(1);
        expect(calls[0].smooth).toBe(false);
    });

    it("centres the first mark even when it is in view already, so it does not move again", () => {
        // 400–420 px lies in the 500 px view (the page jump showed it near the bottom): centred anyway.
        const opened = harness();
        opened.reveal.request(at("first", 400), true, false);
        expect(opened.calls).toEqual([{ top: 160, smooth: false }]);
        // A later mark that is in view stays where it is.
        const later = harness();
        later.reveal.request(at("next", 400), true);
        expect(later.calls).toEqual([]);
    });

    it("scrolls smoothly to a mark asked for later", () => {
        const { reveal, calls } = harness();
        reveal.request(at("first", 3000), true, false);
        reveal.request(at("next", 6000), true);
        expect(calls.map((c) => c.smooth)).toEqual([false, true]);
    });
});
