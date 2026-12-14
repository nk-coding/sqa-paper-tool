import { describe, expect, it } from "vitest";
import { defineComponent } from "vue";
import { FALLBACK_VIEWER, hasOwnViewer, registerSourceViewer, viewerFor } from "./registry";

describe("the viewer registry", () => {
    it("gives code and notes their own viewers and every kind the text diff", () => {
        expect(hasOwnViewer("code")).toBe(true);
        expect(hasOwnViewer("note")).toBe(true);
        expect(viewerFor("note").viewer).not.toBe(viewerFor("code").viewer);
        expect(viewerFor("note").diff).toBe(FALLBACK_VIEWER.diff);
    });

    it("opens a kind it does not know yet as read-only plain text", () => {
        expect(hasOwnViewer("x-future")).toBe(false);
        expect(viewerFor("x-future")).toEqual(FALLBACK_VIEWER);
    });

    it("shows an HTML source as its markup, never rendered (the sandboxed frame comes later)", () => {
        expect(hasOwnViewer("html")).toBe(false);
        expect(viewerFor("html")).toEqual(FALLBACK_VIEWER);
    });

    it("lets a later stream plug in a viewer (and keep the default diff)", () => {
        const Grid = defineComponent({ name: "Grid", render: () => null });
        registerSourceViewer("x-grid", { viewer: Grid });
        expect(viewerFor("x-grid").viewer).toBe(Grid);
        expect(viewerFor("x-grid").diff).toBe(FALLBACK_VIEWER.diff);
    });
});
