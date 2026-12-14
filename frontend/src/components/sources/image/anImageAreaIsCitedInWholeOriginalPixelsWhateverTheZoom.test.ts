import { afterEach, describe, expect, it } from "vitest";
import { flushPromises, mount, type VueWrapper } from "@vue/test-utils";
import { boxBetween, nudgeBox, parseRect, rectSelector } from "@/lib/sources/viewSelectors";
import ImageCanvas from "./ImageCanvas.vue";
import { fitView, frameView, toImage, toScreen, zoomAt } from "./imageView";

/**
 * The image viewer (docs/guide/sources.md#images): a drawn box becomes `rect:x0,y0,x1,y1` in whole
 * original pixels (top-left origin, widened outwards and kept inside the image) at any zoom; zooming
 * keeps the point under the pointer still; arrows nudge the selection, Alt resizes it, Esc clears it.
 */
let wrapper: VueWrapper | null = null;
afterEach(() => {
    wrapper?.unmount();
    wrapper = null;
});

describe("image rectangles", () => {
    it("are read and written as the server spells them, fractions widened", () => {
        expect(parseRect("rect:10,20,110,70")).toEqual({ x0: 10, y0: 20, x1: 110, y1: 70 });
        expect(parseRect("rect:1.5,2.5,3.2,4.9")).toEqual({ x0: 1, y0: 2, x1: 4, y1: 5 });
        expect(parseRect("rect:5,5,5,9")).toBeNull();
        expect(parseRect("L3")).toBeNull();
        expect(rectSelector({ x0: 1, y0: 2, x1: 3, y1: 4 })).toBe("rect:1,2,3,4");
    });

    it("span whole pixels between two points, any direction, clamped to the image", () => {
        expect(boxBetween({ x: 30.4, y: 40.6 }, { x: 10.2, y: 5.9 }, 100, 50)).toEqual({ x0: 10, y0: 5, x1: 31, y1: 41 });
        expect(boxBetween({ x: -20, y: -5 }, { x: 140, y: 80 }, 100, 50)).toEqual({ x0: 0, y0: 0, x1: 100, y1: 50 });
        expect(boxBetween({ x: -20, y: 3 }, { x: -2, y: 8 }, 100, 50)).toBeNull();
    });

    it("are nudged and resized inside the image", () => {
        const box = { x0: 0, y0: 10, x1: 20, y1: 30 };
        expect(nudgeBox(box, -10, 1, 100, 50)).toEqual({ x0: 0, y0: 11, x1: 20, y1: 31 });
        expect(nudgeBox(box, 500, 500, 100, 50)).toEqual({ x0: 80, y0: 30, x1: 100, y1: 50 });
        expect(nudgeBox(box, -50, 5, 100, 50, true)).toEqual({ x0: 0, y0: 10, x1: 1, y1: 35 });
    });
});

describe("zoom and pan", () => {
    it("fits the image, maps screen to image pixels and back, and zooms around the pointer", () => {
        const fit = fitView(1024, 524, { x0: 0, y0: 0, x1: 2000, y1: 1000 });
        expect(fit.scale).toBeCloseTo(0.5);
        expect(toImage(fit, 512, 262)).toEqual({ x: 1000, y: 500 });
        const zoomed = zoomAt(fit, 4, 300, 100, 0.05);
        const before = toImage(fit, 300, 100);
        const after = toImage(zoomed, 300, 100);
        expect(after.x).toBeCloseTo(before.x);
        expect(after.y).toBeCloseTo(before.y);
        expect(toScreen(zoomed, { x0: before.x, y0: before.y, x1: before.x + 1, y1: before.y + 1 }).left).toBeCloseTo(300);
        expect(zoomAt(fit, 1e6, 0, 0, 0.05).scale).toBe(32);
    });

    it("starts focus on the cited rectangle with a margin, never smaller than the whole image", () => {
        const framed = frameView(800, 600, 4000, 3000, { x0: 100, y0: 100, x1: 200, y1: 150 });
        expect(framed.scale).toBeGreaterThan(fitView(800, 600, { x0: 0, y0: 0, x1: 4000, y1: 3000 }).scale);
        expect(framed.scale).toBeLessThanOrEqual(8);
        const huge = frameView(800, 600, 400, 300, { x0: 0, y0: 0, x1: 400, y1: 300 });
        expect(huge.scale).toBeCloseTo(fitView(800, 600, { x0: 0, y0: 0, x1: 400, y1: 300 }).scale);
    });
});

describe("the image canvas", () => {
    const props = { src: "about:blank", width: 100, height: 50, marks: [], tool: "draw" as const, label: "img" };

    it("nudges the selection with the arrows and clears it with Esc", async () => {
        wrapper = mount(ImageCanvas, { props: { ...props, selectable: true, selection: { x0: 10, y0: 10, x1: 20, y1: 20 } } });
        await flushPromises();
        const canvas = wrapper.get("[data-image-canvas]");
        await canvas.trigger("keydown", { key: "ArrowRight", shiftKey: true });
        await canvas.trigger("keydown", { key: "ArrowDown", altKey: true });
        await canvas.trigger("keydown", { key: "Escape" });
        expect(wrapper.emitted("draw")).toEqual([[{ x0: 20, y0: 10, x1: 30, y1: 20 }], [{ x0: 10, y0: 10, x1: 20, y1: 21 }]]);
        expect(wrapper.emitted("clear")).toHaveLength(1);
    });

    it("selects nothing in focus mode", async () => {
        wrapper = mount(ImageCanvas, { props: { ...props, tool: "pan" as const, selectable: false, selection: { x0: 10, y0: 10, x1: 20, y1: 20 } } });
        const canvas = wrapper.get("[data-image-canvas]");
        await canvas.trigger("keydown", { key: "ArrowRight" });
        await canvas.trigger("keydown", { key: "Escape" });
        expect(wrapper.emitted("draw")).toBeUndefined();
        expect(wrapper.emitted("clear")).toBeUndefined();
    });
});
