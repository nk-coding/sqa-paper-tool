// @vitest-environment node
import { describe, expect, it } from "vitest";
import { barSteps, nextLevel, statesAt, type BarItemSpec } from "./barFit";

const items: BarItemSpec[] = [
    { id: "compile", priority: 85, compact: true, hideable: false },
    { id: "status", priority: 60, compact: true, hideable: true },
    { id: "presence", priority: 20, compact: false, hideable: true },
    { id: "download", priority: 40, compact: false, hideable: true },
    { id: "review", priority: 75, compact: false, hideable: false },
];

describe("a bar makes room", () => {
    it("lowest priority first, each item compact before it leaves, never an item that cannot go", () => {
        expect(barSteps(items)).toEqual([
            { id: "presence", to: "hidden" },
            { id: "download", to: "hidden" },
            { id: "status", to: "compact" },
            { id: "status", to: "hidden" },
            { id: "compile", to: "compact" },
        ]);
        expect(statesAt(items, 3)).toEqual({ compile: "full", status: "compact", presence: "hidden", download: "hidden", review: "full" });
        expect(statesAt(items, 99).review).toBe("full");
    });

    it("takes a step while the content is wider than the room and gives it back once the saved width fits", () => {
        expect(nextLevel(0, 5, 520, 400, [])).toBe(1);
        expect(nextLevel(5, 5, 520, 400, [])).toBe(5);
        // Fits; the last step saved 60 px: back only with room for those 60 px.
        expect(nextLevel(2, 5, 380, 400, [30, 60])).toBe(2);
        expect(nextLevel(2, 5, 330, 400, [30, 60])).toBe(1);
        // What a step saved is unknown (the items changed): stay.
        expect(nextLevel(2, 5, 100, 400, [])).toBe(2);
    });
});
