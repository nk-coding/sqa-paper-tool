import { describe, expect, it } from "vitest";
import numberInput from "./number-input/NumberInput.vue?raw";

/**
 * Selects, number boxes, checkboxes, radios, dates and plain text fields come from the ui kit
 * (`components/ui`: Select, NumberInput, Checkbox, RadioGroup, Switch, Input, Textarea), never from the
 * browser: a native control draws itself in the OS look, ignores the theme and (for numbers) changes
 * its value under the scroll wheel. The only native `<input>` left is the hidden file picker.
 */
const sources = import.meta.glob<string>("/src/**/*.vue", { query: "?raw", import: "default", eager: true });

/** Reworked in parallel (share links); remove once it uses NumberInput. */
const PENDING = new Set(["/src/components/editor/share/ShareLinks.vue"]);

const NATIVE_TAG = /<(select|option|datalist)\b/;
const NATIVE_TYPE = /<(input|Input)\b[^>]*\btype="(number|checkbox|radio|date|datetime-local|time|month|week|range|color)"/;
/** A plain `<input>` that is not a hidden file picker. */
const PLAIN_INPUT = /<input\b(?![^>]*\btype="file")[^>]*>/;

function offences(src: string): string[] {
    const template = src.slice(src.indexOf("<template"));
    return [NATIVE_TAG, NATIVE_TYPE, PLAIN_INPUT].flatMap((re) => {
        const m = template.match(re);
        return m ? [m[0].replace(/\s+/g, " ").slice(0, 80)] : [];
    });
}

const outsideKit = Object.entries(sources).filter(([file]) => !file.startsWith("/src/components/ui/"));

describe("no plain browser form controls outside the ui kit", () => {
    it("finds the app's components to check", () => {
        expect(outsideKit.length).toBeGreaterThan(50);
    });

    it("uses the ui kit for every select, number, checkbox, radio, date and text field", () => {
        const offenders = outsideKit
            .filter(([file]) => !PENDING.has(file))
            .flatMap(([file, src]) => offences(src).map((o) => `${file}: ${o}`));
        expect(offenders).toEqual([]);
    });

    it("keeps the allow-list honest: a pending file still has an offence", () => {
        for (const file of PENDING) {
            const src = sources[file];
            if (src) expect(offences(src), `${file} is clean now, drop it from PENDING`).not.toEqual([]);
        }
    });

    it("draws the number box over reka's NumberField, which leaves the wheel to the page", () => {
        expect(numberInput).toContain("<NumberField");
        expect(numberInput).toContain("disable-wheel-change");
    });
});
