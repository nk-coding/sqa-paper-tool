import { describe, expect, it } from "vitest";
import { dataView } from "./data/dataFormat";
import { FALLBACK_VIEWER, hasOwnViewer, viewerFor } from "./registry";

/** Images and data bring their own viewer and diff (ADR 2 §11); data picks grid, tree or text by format. */
describe("image and data viewers", () => {
    it("are registered with their own diffs", () => {
        for (const kind of ["image", "data"]) {
            expect(hasOwnViewer(kind)).toBe(true);
            expect(viewerFor(kind).viewer).not.toBe(FALLBACK_VIEWER.viewer);
            expect(viewerFor(kind).diff).not.toBe(FALLBACK_VIEWER.diff);
        }
        expect(viewerFor("image").viewer).not.toBe(viewerFor("data").viewer);
    });

    it("open CSV and TSV as a grid, JSON as a tree and logs as text", () => {
        expect(["csv", "tsv", "json", "log", "txt", ""].map(dataView)).toEqual(["table", "table", "json", "log", "log", "log"]);
    });
});
