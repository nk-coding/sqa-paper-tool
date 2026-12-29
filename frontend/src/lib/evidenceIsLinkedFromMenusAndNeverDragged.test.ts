import { describe, expect, it } from "vitest";

/**
 * The reader and the sources replace the manuscript in the main area, so dragging evidence into the text
 * or onto a claim had to cross a view switch; it was removed (docs/guide/writing-claims.md: *Link claim…*,
 * *Add evidence*, *Link to claim…*).
 */
const views = import.meta.glob<string>(
    ["../components/paper/*.vue", "../components/related/**/*.vue", "../components/sources/SourceSelectionBar.vue", "../components/editor/annotations/**/*.vue"],
    { query: "?raw", import: "default", eager: true },
);

describe("evidence", () => {
    it("is not draggable in the reader, the search hits or a source, and claims are no drop target", () => {
        expect(Object.keys(views).length).toBeGreaterThan(10);
        const dragging = Object.entries(views).filter(([, src]) => /@dragstart|:draggable=|@drop=/.test(src)).map(([path]) => path);
        expect(dragging).toEqual([]);
    });
});
