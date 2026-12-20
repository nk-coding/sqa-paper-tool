// @vitest-environment node
import { describe, expect, it } from "vitest";
import input from "./input/Input.vue?raw";
import numberField from "./number-field/NumberFieldInput.vue?raw";
import select from "./select/SelectTrigger.vue?raw";
import textarea from "./textarea/Textarea.vue?raw";

// CSS through `?raw` comes back empty under vitest's css handling; read the file itself.
const { readFileSync } = (globalThis as unknown as {
    process: { getBuiltinModule(id: "node:fs"): { readFileSync(path: string, encoding: "utf8"): string } };
}).process.getBuiltinModule("node:fs");
const css = readFileSync(decodeURIComponent(new URL("../../index.css", import.meta.url).pathname), "utf8");

const FIELDS = { input, numberField, select, textarea };

describe("fields are filled boxes with a darker edge", () => {
    it.each(Object.entries(FIELDS))("%s has the field fill and edge, never a see-through box", (_, src) => {
        expect(src).toMatch(/\bbg-field\b/);
        expect(src).toMatch(/\bborder-input\b/);
        expect(src).not.toMatch(/\bbg-transparent\b(?! file:)|dark:bg-input\/30/);
    });

    it("draws the edge darker than the hairline between surfaces, in literal colours Monaco can read", () => {
        const light = css.slice(0, css.search(/^\.dark\s*\{/m));
        expect(light).toMatch(/--input: oklch\(0\.13 [^)]*\/ 18%\)/);
        expect(light).toMatch(/--field: var\(--background\)/);
        expect(css).toMatch(/\.dark\s*\{[\s\S]*?--input: oklch\(1 0 0 \/ 22%\)/);
    });
});
