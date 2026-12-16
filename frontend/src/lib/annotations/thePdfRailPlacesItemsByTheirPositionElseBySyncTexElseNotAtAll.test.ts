// @vitest-environment node
// Guard (ADR 5 §2): the PDF layout's rail places an item by the build's exact position of its anchor
// (no source text needed), else by the SyncTeX boxes of its source lines, else not at all (then it is
// listed as not in the PDF). Cards go in reading order: page, line, start.
import { describe, expect, it } from "vitest";
import type { BuildPositions } from "@/lib/positions/load";
import { parseSyncTex } from "@/lib/synctex";
import { comparePlaces, placeOf, placeTop } from "./pdfPlaces";
import type { Anchor } from "./types";

const PT = 65781.76;
const sp = (pt: number) => Math.round(pt * PT);
/** Page 1 of main.tex: source line 2 typeset at baseline 100, line 3 at 112. */
const SYNC = parseSyncTex([
    "SyncTeX Version:1", "Input:1:./main.tex", "Output:pdf", "Magnification:1000", "Unit:1", "X Offset:0", "Y Offset:0", "Content:",
    "{1", `[1,1:${sp(72)},${sp(700)}:${sp(400)},${sp(600)},0`,
    `(1,2:${sp(72)},${sp(100)}:${sp(400)},${sp(8)},${sp(2)}`, `x1,2:${sp(72)},${sp(100)}`, `x1,2:${sp(300)},${sp(100)}`, ")",
    `(1,3:${sp(72)},${sp(112)}:${sp(400)},${sp(8)},${sp(2)}`, `x1,3:${sp(72)},${sp(112)}`, `x1,3:${sp(300)},${sp(112)}`, ")",
    "]", "}1", "Postamble:",
].join("\n"));
const TEXT = "\\section{A}\nfirst line of text\nsecond line of text\n";

const anchor = (over: Partial<Anchor> = {}): Anchor => ({
    id: "a1", file_id: "f1", path: "main.tex", start: TEXT.indexOf("second"), end: TEXT.indexOf("second") + 6,
    quote: "second", state: "ok", confidence: 1, rel_start: null, rel_end: null, ...over,
});
const positions = (items: BuildPositions["items"]): BuildPositions => ({ status: "ready", items, sentences: [] });
const texts = (id: string) => (id === "f1" ? TEXT : null);

describe("placing review items in the PDF", () => {
    it("takes the build's exact position of the anchor, without its text", () => {
        const src = { positions: positions({ a1: { start: { page: 2, x: 90, y: 300, h: 10 }, end: { page: 2, x: 140, y: 300, h: 10 } } }), sync: null, textOf: () => null };
        expect(placeOf(anchor(), src)).toEqual({ page: 2, top: 290, x: 90, exact: true });
    });

    it("falls back to the SyncTeX boxes of the anchor's source lines", () => {
        const place = placeOf(anchor(), { positions: positions({}), sync: SYNC, textOf: texts });
        expect(place).toMatchObject({ page: 1, exact: false });
        expect(place!.top).toBeGreaterThan(100); // line 3 is the second typeset line (baseline 112)
        expect(place!.top).toBeLessThan(112);
    });

    it("places nothing it cannot find: an orphan, a file the build does not typeset, an unknown text", () => {
        const src = { positions: positions({}), sync: SYNC, textOf: texts };
        expect(placeOf(anchor({ state: "orphaned" }), src)).toBeNull();
        expect(placeOf(anchor({ path: "notes/todo.md" }), src)).toBeNull();
        expect(placeOf(anchor({ file_id: "f2" }), src)).toBeNull();
    });

    it("orders by page, then line, then start; a place's top follows the page tops and the zoom", () => {
        const a = { page: 1, top: 500, x: 72, exact: true };
        const b = { page: 2, top: 100, x: 72, exact: true };
        const c = { page: 2, top: 100, x: 300, exact: true };
        expect([c, b, a].sort(comparePlaces)).toEqual([a, b, c]);
        expect(placeTop(b, [16, 900], 1.5)).toBe(900 + 150);
        expect(placeTop(b, [16, 700], 1)).toBe(800);
        expect(placeTop({ ...b, page: 3 }, [16, 700], 1)).toBeNull();
    });
});
