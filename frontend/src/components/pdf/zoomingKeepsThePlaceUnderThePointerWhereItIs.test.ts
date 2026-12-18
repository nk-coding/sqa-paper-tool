import { describe, expect, it } from "vitest";
import { COLUMN_PAD, pageAt, pageBox, pageTops } from "./pageWindow";
import { anchorOn, scrollKeeping, wheelZoom, type ContentBox, type ViewPoint } from "./zoomAnchor";

// A column as the viewer lays it out: A4 pages centred in a column of `width` px (wider when the pages are).
const A4 = { width: 595, height: 842 };
const COUNT = 40;
const VIEW = { width: 900, height: 700 };

function boxOf(n: number, scale: number): ContentBox {
    const tops = pageTops(COUNT, () => A4, scale);
    const { w, h } = pageBox(A4, scale);
    const column = Math.max(VIEW.width, w + 2 * COLUMN_PAD);
    return { left: (column - w) / 2, top: tops[n - 1], width: w, height: h };
}

/** The document point (PDF pt on its page) shown at viewport point `at`. */
function pointAt(at: ViewPoint, scroll: ViewPoint, scale: number) {
    const tops = pageTops(COUNT, () => A4, scale);
    const page = pageAt(tops, scroll.y + at.y);
    const box = boxOf(page, scale);
    // The page's box is whole pixels (pageBox): its shares map onto the page's points.
    return { page, x: ((scroll.x + at.x - box.left) / box.width) * A4.width, y: ((scroll.y + at.y - box.top) / box.height) * A4.height };
}

/** Zoom from `from` to `to` around `at`, as usePdfZoom does: anchor, relayout, scroll back. */
function zoomAround(at: ViewPoint, scroll: ViewPoint, from: number, to: number): ViewPoint {
    const page = pageAt(pageTops(COUNT, () => A4, from), scroll.y + at.y);
    const anchor = anchorOn(page, boxOf(page, from), at, scroll);
    return scrollKeeping(anchor, boxOf(page, to));
}

describe("zooming keeps the place under the pointer where it is", () => {
    it("holds the word under the pointer deep into a long document, across the page gaps", () => {
        const scroll = { x: 0, y: 25_000 };
        const at = { x: 610, y: 420 };
        const before = pointAt(at, scroll, 1);
        const after = zoomAround(at, scroll, 1, 1.8);
        const now = pointAt(at, after, 1.8);
        expect(now.page).toBe(before.page);
        expect(now.x).toBeCloseTo(before.x, 6);
        expect(now.y).toBeCloseTo(before.y, 6);
    });

    it("holds it when zooming out again, the page narrower than the column and centred", () => {
        const scroll = { x: 300, y: 40_000 };
        const at = { x: 120, y: 80 };
        const before = pointAt(at, scroll, 2.2);
        const after = zoomAround(at, scroll, 2.2, 0.9);
        const now = pointAt(at, after, 0.9);
        expect(now.page).toBe(before.page);
        expect(now.y).toBeCloseTo(before.y, 6);
        // Across, the page now fits the column and is centred: the browser clamps the scroll there.
    });

    it("keeps the centre of the view for the toolbar's buttons and the keys", () => {
        const scroll = { x: 0, y: 9_000 };
        const centre = { x: VIEW.width / 2, y: VIEW.height / 2 };
        const before = pointAt(centre, scroll, 1);
        const after = zoomAround(centre, scroll, 1, 1.2);
        const now = pointAt(centre, after, 1.2);
        expect(now.page).toBe(before.page);
        expect(now.y).toBeCloseTo(before.y, 6);
    });

    it("zooms in for a wheel turned up (pinch out) and out for one turned down", () => {
        expect(wheelZoom(1, -10)).toBeGreaterThan(1);
        expect(wheelZoom(1, 10)).toBeLessThan(1);
        expect(wheelZoom(wheelZoom(1, 10), -10)).toBeCloseTo(1, 9);
    });
});
