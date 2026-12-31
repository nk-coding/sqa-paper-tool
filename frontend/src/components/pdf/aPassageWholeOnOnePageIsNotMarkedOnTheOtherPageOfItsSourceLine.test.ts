// @vitest-environment node
import { describe, expect, it, vi } from "vitest";
import { effectScope, nextTick, shallowRef } from "vue";
import type { PdfMark } from "./mark";
import { useMarksWhereTheyStand, whereItStands, type PageText } from "./markPages";
import { passageSegments } from "./passageMatch";
import type { PDFDocumentProxy } from "./pdfjs";
import { joinTextItems } from "./pdfSearch";

/** Lines of text, 12 pt apart from `top`, each one item. */
function page(lines: string[], top: number): PageText {
    return { ...joinTextItems(lines), boxes: lines.map((_, i) => ({ left: 50, top: top + i * 12, right: 300, bottom: top + i * 12 + 9 })) };
}
/** One source line over a page break; "Palladio models" stands again further down page 2, outside the region. */
const PAGE1 = page(["PerOpteryx optimizes Palladio models", "over degrees of freedom and the number of"], 690);
const PAGE2 = page(["servers [7]. Refactoring-based approaches", "search sequences of refactorings.", "Other text.", "More text.", "SimuLizar simulates Palladio models too."], 200);
const texts = new Map([[1, PAGE1], [2, PAGE2]]);

const mark = (latex: string, exact?: boolean): PdfMark => ({
    pages: [{ page: 1, rects: [[50, 690, 300, 711]] }, { page: 2, rects: [[77, 200, 147, 209]] }],
    segments: passageSegments(latex), tone: "thread", nonce: 1, exact,
});
const pagesOf = (m: PdfMark | null) => m?.pages.map((p) => p.page);
const placed = (m: PdfMark) => pagesOf(whereItStands(m, (n) => texts.get(n)));

describe("a passage whole on one page is not marked on the other page of its source line", () => {
    it("drops the page without the words, though they stand elsewhere on it", () => {
        expect(placed(mark("Palladio models"))).toEqual([1]);
        expect(placed(mark("Refactoring-based approaches"))).toEqual([2]);
    });

    it("keeps both pages of a passage the break cuts, one found nowhere, and an exact one", () => {
        expect(placed(mark("over degrees of freedom and the number of servers~\\cite{K}"))).toEqual([1, 2]);
        expect(placed(mark("words that are nowhere"))).toEqual([1, 2]);
        expect(placed(mark("Palladio models", true))).toEqual([1, 2]);
    });

    it("waits for the pages' text, so the wrong page is neither marked nor scrolled to meanwhile", async () => {
        const H = 800;
        const getPage = vi.fn(async (n: number) => {
            const t = texts.get(n)!;
            const items = t.boxes.map((b, i) => ({
                str: t.text.slice(t.starts[i], t.starts[i + 1]), transform: [9, 0, 0, 9, b.left, H - b.bottom], width: b.right - b.left, height: b.bottom - b.top,
            }));
            return { view: [0, 0, 600, H], getTextContent: async () => ({ items }) };
        });
        const doc = shallowRef({ getPage } as unknown as PDFDocumentProxy);
        const m = mark("Palladio models");
        const item = { key: "a", pages: m.pages, segments: m.segments, tone: m.tone };
        const scope = effectScope();
        const out = scope.run(() => useMarksWhereTheyStand(doc, () => m, () => [item]))!;
        expect(out.mark.value).toBeNull();
        expect(out.items.value).toEqual([]);
        await vi.waitFor(() => expect(pagesOf(out.mark.value)).toEqual([1]));
        expect(out.items.value.map((i) => i.pages.map((p) => p.page))).toEqual([[1]]);
        expect(getPage).toHaveBeenCalledTimes(2);
        const first = out.mark.value;
        await nextTick();
        expect(out.mark.value).toBe(first);
        scope.stop();
    });
});
