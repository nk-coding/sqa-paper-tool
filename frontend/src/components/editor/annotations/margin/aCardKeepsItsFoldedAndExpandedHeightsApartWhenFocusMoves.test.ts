// Guard: the review margin lays cards out by their measured heights, kept per card and state
// (folded / expanded). One element is re-keyed when its card is focused or unfocused; what it
// measures afterwards (a new reply, folded replies) must land under the new key, or the margin
// stacks the cards below on a stale height and they overlap.
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { heightKey, useCardHeights } from "./useCardHeights";

type Callback = (entries: { target: Element; borderBoxSize: { blockSize: number }[] }[]) => void;
let callback: Callback;
const sizes = new Map<Element, number>();
const observed = new Set<Element>();

class FakeObserver {
    constructor(cb: Callback) {
        callback = cb;
    }
    observe(el: Element) {
        observed.add(el);
        report(el); // a fresh observation reports the current size
    }
    unobserve(el: Element) {
        observed.delete(el);
    }
    disconnect() {
        observed.clear();
    }
}
const report = (el: Element) => observed.has(el) && callback([{ target: el, borderBoxSize: [{ blockSize: sizes.get(el) ?? 0 }] }]);
const resize = (el: Element, h: number) => {
    sizes.set(el, h);
    report(el);
};

beforeEach(() => {
    vi.stubGlobal("ResizeObserver", FakeObserver);
    vi.spyOn(console, "warn").mockImplementation(() => {}); // onBeforeUnmount outside a component
});
afterEach(() => {
    vi.unstubAllGlobals();
    vi.restoreAllMocks();
    sizes.clear();
    observed.clear();
});

describe("useCardHeights", () => {
    it("records the folded size under the folded key after the card is unfocused", () => {
        const { heights, track } = useCardHeights();
        const card = document.createElement("article");
        resize(card, 60);
        track(heightKey("t1", false), card);
        expect(heights.get("t1")).toBe(60);

        track(heightKey("t1", true), card); // focused: the same element, now expanded
        resize(card, 180);
        expect(heights.get("t1#open")).toBe(180);

        track(heightKey("t1", false), card); // unfocused again; a reply was added meanwhile
        resize(card, 90);
        expect(heights.get("t1")).toBe(90);
        expect(heights.get("t1#open")).toBe(180);
    });

    it("measures at once when the key changes even if the size does not", () => {
        const { heights, track } = useCardHeights();
        const card = document.createElement("article");
        resize(card, 60);
        track(heightKey("t1", true), card);
        sizes.set(card, 75); // changed while observed under another key, no report yet
        track(heightKey("t1", false), card);
        expect(heights.get("t1")).toBe(75);
    });

    it("keeps a height after its card leaves the DOM", () => {
        const { heights, track } = useCardHeights();
        const card = document.createElement("article");
        resize(card, 60);
        track("t1", card);
        track("t1", null);
        expect(observed.has(card)).toBe(false);
        expect(heights.get("t1")).toBe(60);
    });
});
