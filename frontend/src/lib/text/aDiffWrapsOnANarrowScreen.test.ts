// @vitest-environment node
import { describe, expect, it } from "vitest";

/** Every diff in the UI wraps its text (`diff-text` in index.css: whitespace kept, long words, LaTeX
 *  commands and URLs broken anywhere) instead of running off a narrow screen. */
// Read from disk, as theStackingScaleKeepsTooltipsAndPopoversAboveScrollThumbs.test.ts does (vitest
// hands stylesheets over empty; the app's types know no Node).
const { readFileSync } = (globalThis as unknown as {
    process: { getBuiltinModule(id: "node:fs"): { readFileSync(path: string, encoding: "utf8"): string } };
}).process.getBuiltinModule("node:fs");
const SRC = decodeURIComponent(new URL("../..", import.meta.url).pathname);
const read = (p: string) => readFileSync(SRC + p, "utf8");
const RENDERERS = [
    "components/editor/annotations/parts/DiffPreview.vue",
    "components/editor/history/DiffView.vue",
    "components/sources/viewers/WebSourceDiff.vue",
];

describe("a diff wraps on a narrow screen", () => {
    it("defines diff-text as kept whitespace that breaks anywhere", () => {
        const rule = /@utility diff-text \{([^}]*)\}/.exec(read("index.css"))?.[1] ?? "";
        expect(rule).toContain("white-space: pre-wrap");
        expect(rule).toContain("overflow-wrap: anywhere");
    });

    it.each(RENDERERS)("%s draws its text with diff-text and never unwrapped", (file) => {
        const src = read(file);
        expect(src).toContain("diff-text");
        expect(src).not.toMatch(/whitespace-pre(?!-wrap)|whitespace-nowrap|overflow-x-auto/);
    });
});
