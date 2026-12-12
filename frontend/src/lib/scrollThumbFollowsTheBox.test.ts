import { describe, expect, it } from "vitest";
import { MIN_THUMB_PX, thumbGeometry } from "./scrollThumb";

describe("thumbGeometry", () => {
    it("sizes the thumb by the visible share of the content", () => {
        const g = thumbGeometry(402, 804, 0);
        expect(g.size).toBe(200);
        expect(g.pos).toBe(0);
        expect(g.scrollable).toBe(402);
    });

    it("ends at the track's end when scrolled to the bottom", () => {
        const g = thumbGeometry(402, 804, 402);
        expect(g.pos + g.size).toBe(400);
    });

    it("keeps a grip on very long content", () => {
        expect(thumbGeometry(100, 100_000, 0).size).toBe(MIN_THUMB_PX);
    });

    it("clamps overscroll", () => {
        const g = thumbGeometry(100, 200, 500);
        expect(g.pos).toBe(g.travel);
    });
});
