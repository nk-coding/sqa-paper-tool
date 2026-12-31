/**
 * On which pages a word-matched mark belongs. SyncTeX gives a passage the boxes of its whole source
 * line, and a line that crosses a page break has boxes on both pages, though the passage may stand on
 * one of them only. Each page is painted on its own and falls back to its boxes when it does not find
 * the words, so the pages are compared here first: once a page shows the whole passage, pages that do
 * not are dropped. A passage the break itself cuts (whole on no page) keeps all its pages.
 */
import { computed, shallowRef, watch, type ComputedRef, type Ref } from "vue";
import type { ItemMark, PdfMark } from "./mark";
import { holdsWholePassage, itemAt, itemsInRegion, type Box } from "./passageMatch";
import type { PDFDocumentProxy, PDFPageProxy } from "./pdfjs";
import { joinTextItems } from "./pdfSearch";

/** A page's text and where its items stand (PDF points, top-left origin, like a mark's rects). */
export interface PageText {
    text: string;
    starts: number[];
    boxes: Box[];
}

type Mark = Pick<PdfMark, "pages" | "segments" | "exact">;

/** Whether the pages of `m` must be compared (several pages, and words to find on them). */
const undecided = (m: Mark) => !m.exact && m.pages.length > 1 && m.segments.some(Boolean);

function showsWhole(page: PageText, rects: readonly number[][], segments: readonly string[]): boolean {
    const region = rects.map(([left, top, right, bottom]) => ({ left, top, right, bottom }));
    const inRegion = itemsInRegion(page.boxes, region);
    return holdsWholePassage(page.text, segments, (offset) => inRegion[itemAt(page.starts, offset)] ?? false);
}

/** `m` on the pages that show its passage; null while the text of one of its pages is not known. */
export function whereItStands<M extends Mark>(m: M, textOf: (page: number) => PageText | undefined): M | null {
    if (!undecided(m)) return m;
    const texts = m.pages.map((p) => textOf(p.page));
    if (texts.some((t) => !t)) return null;
    const pages = m.pages.filter((p, i) => showsWhole(texts[i]!, p.rects, m.segments));
    return pages.length && pages.length < m.pages.length ? { ...m, pages } : m;
}

async function readPage(page: PDFPageProxy): Promise<PageText> {
    const [x0, , , y1] = page.view;
    const items = (await page.getTextContent()).items.flatMap((it) => ("str" in it ? [it] : []));
    const boxes = items.map((it) => {
        const left = it.transform[4] - x0;
        const bottom = y1 - it.transform[5];
        return { left, top: bottom - it.height, right: left + it.width, bottom };
    });
    return { ...joinTextItems(items.map((it) => it.str)), boxes };
}

/** The viewer's `mark` and `items` on the pages that show them; those still being looked up are left out. */
export function useMarksWhereTheyStand(
    doc: Ref<PDFDocumentProxy | null>, mark: () => PdfMark | null, items: () => readonly ItemMark[],
): { mark: ComputedRef<PdfMark | null>; items: ComputedRef<readonly ItemMark[]> } {
    const texts = shallowRef<ReadonlyMap<number, PageText>>(new Map());
    let asked = new Set<number>();
    /** Answers per mark: the same object while the mark stays (a new one would repaint its pages). */
    let settled = new WeakMap<Mark, Mark>();

    function settle<M extends Mark>(m: M): M | null {
        const known = texts.value;
        const before = settled.get(m) as M | undefined;
        if (before) return before;
        const now = whereItStands(m, (n) => known.get(n));
        if (now) settled.set(m, now);
        return now;
    }

    async function read(d: PDFDocumentProxy, n: number) {
        // A page that cannot be read shows nothing: its mark then keeps all its pages.
        const text = await d.getPage(n).then(readPage).catch(() => ({ text: "", starts: [0], boxes: [] }));
        if (doc.value === d) texts.value = new Map(texts.value).set(n, text);
    }

    watch(doc, () => {
        asked = new Set();
        settled = new WeakMap();
        texts.value = new Map();
    }, { flush: "sync" });
    watch([doc, mark, items], ([d, m, list]) => {
        if (!d) return;
        for (const it of m ? [m, ...list] : list) {
            if (!undecided(it)) continue;
            for (const { page } of it.pages) {
                if (asked.has(page)) continue;
                asked.add(page);
                void read(d, page);
            }
        }
    }, { immediate: true });

    return {
        mark: computed(() => {
            const m = mark();
            return m && settle(m);
        }),
        items: computed(() => items().flatMap((it) => settle(it) ?? [])),
    };
}
