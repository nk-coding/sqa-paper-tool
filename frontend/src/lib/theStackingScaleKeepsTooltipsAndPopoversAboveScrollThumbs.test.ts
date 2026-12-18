// Guard: one stacking scale (index.css `--z-*`, lib/layers.ts). Tooltips and popovers float over
// every scroll thumb of the page; a thumb sits at its box's surface, never over everything; no
// component sets a raw z-index at or above the scroll-thumb layer outside the scale.
// @vitest-environment node
import { describe, expect, it } from "vitest";
import { LAYERS, thumbZ } from "./layers";

// Read from disk: vitest hands stylesheets over empty, even as `?raw`. The app's types know no Node,
// so the two calls used are typed here.
interface NodeFs {
    readdirSync(dir: string, o: { recursive: true; encoding: "utf8" }): string[];
    readFileSync(path: string, encoding: "utf8"): string;
}
const { readdirSync, readFileSync } = (globalThis as unknown as { process: { getBuiltinModule(id: "node:fs"): NodeFs } }).process.getBuiltinModule("node:fs");
const SRC = decodeURIComponent(new URL("..", import.meta.url).pathname);
const sources = Object.fromEntries(
    readdirSync(SRC, { recursive: true, encoding: "utf8" })
        .filter((p) => /\.(vue|ts|css)$/.test(p) && !p.endsWith(".test.ts"))
        .map((p) => [`/src/${p}`, readFileSync(SRC + p, "utf8")]),
);
const css = sources["/src/index.css"];
const scale = Object.fromEntries([...css.matchAll(/--z-([a-z-]+):\s*(\d+);/g)].map((m) => [m[1], Number(m[2])]));
const file = (end: string) => Object.entries(sources).find(([p]) => p.endsWith(end))?.[1] ?? "";

describe("the stacking scale", () => {
    it("defines every layer, in order", () => {
        expect(Object.keys(scale)).toEqual([...LAYERS]);
        const values = LAYERS.map((l) => scale[l]);
        expect(values).toEqual([...values].sort((a, b) => a - b));
        expect(new Set(values).size).toBe(values.length);
    });

    it("puts tooltips over popovers over dialogs over side panels over page scroll thumbs", () => {
        const order = ["scroll-thumb", "panel", "dialog", "popover", "tooltip", "toast"].map((l) => scale[l]);
        expect(order).toEqual([...order].sort((a, b) => a - b));
    });

    it("draws a page box's thumb at the scroll-thumb layer and a surface's just above that surface", () => {
        const thumb = scale["scroll-thumb"];
        expect(thumbZ(null, thumb)).toBe(thumb);
        expect(thumbZ(scale.sticky, thumb)).toBe(thumb);
        expect(thumbZ(scale.dialog, thumb)).toBe(scale.dialog + 1);
        expect(thumbZ(scale.popover, thumb)).toBeLessThan(scale.tooltip);
        expect(thumbZ(scale.dialog, thumb)).toBeLessThan(scale.popover);
    });

    it("is what the overlay kit uses", () => {
        expect(file("/ui/tooltip/TooltipContent.vue")).toContain("z-(--z-tooltip)");
        for (const f of ["/ui/popover/PopoverContent.vue", "/ui/dropdown-menu/DropdownMenuContent.vue", "/ui/context-menu/ContextMenuContent.vue", "/ui/select/SelectContent.vue"]) {
            expect(file(f), f).toContain("z-(--z-popover)");
        }
        for (const f of ["/ui/dialog/DialogContent.vue", "/ui/dialog/DialogOverlay.vue", "/ui/alert-dialog/AlertDialogContent.vue"]) {
            expect(file(f), f).toContain("z-(--z-dialog)");
        }
        const layer = file("/ui/scroll-area/ScrollThumbLayer.vue");
        expect(layer).toContain("thumbZ(surfaceZ(el)");
        expect(layer).not.toMatch(/\bfixed inset-0 z-/);
    });

    it("has no raw z-index at or above the scroll-thumb layer anywhere else", () => {
        const RAW = [/\bz-\[(\d+)\]/g, /(?<![\w-])z-(\d+)\b/g, /z-index:\s*(\d+)/g, /zIndex\s*=\s*["']?(\d+)/g, /zIndex:\s*["']?(\d+)/g];
        const high = Object.entries(sources)
            .filter(([p]) => !p.endsWith("/src/index.css"))
            .flatMap(([p, src]) => RAW.flatMap((re) => [...src.matchAll(re)]).filter((m) => Number(m[1]) >= scale["scroll-thumb"]).map((m) => `${p}: ${m[0]}`));
        expect(high).toEqual([]);
    });
});
