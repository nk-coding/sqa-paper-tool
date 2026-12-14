import { describe, expect, it } from "vitest";

/** `sources.css` holds the marks every viewer draws (`src-rect`, `src-cell-*`, `src-cited-*`). Loaded only by
 *  a Monaco helper, an image opened directly showed its cited rectangle without a border (2026-12-15). */
const sources = import.meta.glob<string>("/src/components/sources/**/*.{ts,vue}", { query: "?raw", import: "default", eager: true });

describe("every viewer gets the shared mark styles", () => {
    it("the registry, which every source view loads, imports sources.css", () => {
        expect(sources["/src/components/sources/registry.ts"]).toMatch(/^import "\.\/sources\.css";$/m);
    });

    it("no single viewer helper imports it on its own", () => {
        const others = Object.entries(sources).filter(([f, src]) => !f.endsWith("/registry.ts") && !f.endsWith(".test.ts") && /sources\.css/.test(src));
        expect(others.map(([f]) => f)).toEqual([]);
    });
});
