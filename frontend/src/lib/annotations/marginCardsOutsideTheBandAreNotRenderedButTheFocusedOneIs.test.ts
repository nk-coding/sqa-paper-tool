import { describe, expect, it } from "vitest";
import { layoutMargin, type MarginItem } from "./marginLayout";
import { cardsInBand, marginBand, sameItems, samePlacements } from "./marginWindow";

/** 300 comments, one every 40 px of the document, 60 px cards (they stack). */
const items: MarginItem[] = Array.from({ length: 300 }, (_, n) => ({ id: `t${n}`, anchor: n * 40, height: 60 }));
const placed = layoutMargin(items, { gap: 8 });

describe("the review margin's rendered cards", () => {
    it("are the ones within a screen of the view, not all of the file's", () => {
        const band = marginBand(-5000, 800); // the editor scrolled 5000 px down, margin 800 px high
        expect(band).toEqual({ top: 4200, bottom: 6600 });
        const shown = cardsInBand(placed, band, new Set());
        expect(shown.length).toBeGreaterThan(10);
        expect(shown.length).toBeLessThan(60);
        expect(shown.every((p) => p.top + p.height >= band.top && p.top <= band.bottom)).toBe(true);
    });

    it("always include the focused card, the draft and the one being dropped on, wherever they are", () => {
        const shown = cardsInBand(placed, marginBand(0, 800), new Set(["t299", "t150"]));
        const ids = shown.map((p) => p.id);
        expect(ids).toContain("t299");
        expect(ids).toContain("t150");
        expect(ids).toContain("t0");
        expect(ids.indexOf("t150")).toBeLessThan(ids.indexOf("t299")); // layout order
    });

    it("are laid out again only when an item's line or height changed", () => {
        const same = items.map((i) => ({ ...i }));
        expect(sameItems(items, same)).toBe(true);
        expect(sameItems(items, same.map((i, n) => (n === 7 ? { ...i, height: 61 } : i)))).toBe(false);
        expect(sameItems(items, same.slice(1))).toBe(false);
        const a = cardsInBand(placed, marginBand(0, 800), new Set());
        expect(samePlacements(a, cardsInBand(placed, marginBand(-10, 800), new Set()))).toBe(true);
    });
});
