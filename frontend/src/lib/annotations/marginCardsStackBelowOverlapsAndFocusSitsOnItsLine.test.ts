import { describe, expect, it } from "vitest";
import { layoutMargin, marginExtent, type MarginItem } from "./marginLayout";

const item = (id: string, anchor: number, height = 40): MarginItem => ({ id, anchor, height });
const tops = (items: MarginItem[], focus?: string, minTop = 0) =>
    Object.fromEntries(layoutMargin(items, { focus, gap: 10, minTop }).map((p) => [p.id, p.top]));

describe("review margin layout", () => {
    it("keeps cards on their lines when they do not overlap", () => {
        const placed = layoutMargin([item("b", 200), item("a", 0), item("c", 100)], { gap: 10 });
        expect(placed.map((p) => [p.id, p.top, p.displaced])).toEqual([
            ["a", 0, false],
            ["c", 100, false],
            ["b", 200, false],
        ]);
    });

    it("stacks overlapping cards downward and marks them for a connector", () => {
        const placed = layoutMargin([item("a", 0), item("b", 20), item("c", 30, 20), item("d", 300)], { gap: 10 });
        expect(placed.map((p) => [p.id, p.top, p.displaced])).toEqual([
            ["a", 0, false],
            ["b", 50, true],
            ["c", 100, true],
            ["d", 300, false],
        ]);
    });

    it("puts the focused card on its line and moves the cards before it up", () => {
        expect(tops([item("a", 100), item("b", 110), item("c", 120), item("d", 130)], "c")).toEqual({
            a: 20, b: 70, c: 120, d: 170,
        });
    });

    it("leaves cards before the focus stacked downward when they do not reach into it", () => {
        expect(tops([item("a", 100), item("b", 110), item("c", 600)], "c")).toEqual({ a: 100, b: 150, c: 600 });
    });

    it("never moves cards above the top: the focused card then stays as close as it can", () => {
        expect(tops([item("a", 0), item("b", 5), item("c", 10)], "c")).toEqual({ a: 0, b: 50, c: 100 });
        expect(tops([item("a", 0), item("b", 5)], "b", 8)).toEqual({ a: 8, b: 58 });
    });

    it("orders cards on the same line stably and ignores an unknown focus", () => {
        const placed = layoutMargin([item("y", 50), item("x", 50)], { focus: "gone", gap: 10 });
        expect(placed.map((p) => [p.id, p.top])).toEqual([["x", 50], ["y", 100]]);
    });

    it("reports how far the cards reach", () => {
        expect(marginExtent(layoutMargin([item("a", 0, 30), item("b", 10, 50)], { gap: 10 }))).toBe(90);
        expect(marginExtent([])).toBe(0);
    });
});
