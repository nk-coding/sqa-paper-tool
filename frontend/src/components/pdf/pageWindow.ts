/**
 * Which pages of a long PDF are mounted as page components (docs/develop/architecture.md, "Long
 * PDFs and margins"). Every page has a box in the column, but only the pages in a window around the view are
 * `PdfPage`s (page proxy, raster, text layer, observer); the rest are plain boxes of the same size,
 * so the scroll height and the scrollbar never move when the window does.
 *
 * The column's geometry is computed, not measured: page sizes at scale 1 (page 1's box until a
 * page's own is known), the zoom, the gap between pages and the column's padding. Pure functions,
 * no DOM: the window follows the scroll position in O(log n).
 */
import type { PageSize } from "./usePdfDocument";

/** Gap between pages (px), and the column's padding: one gap on every side of every page, the first
 *  page's top included (a page jump keeps one gap above the page, a fitted page one at each side).
 *  The template uses the same numbers. */
export const PAGE_GAP = 12;
export const COLUMN_PAD = PAGE_GAP;
/** Mounted beyond the visible part, in viewport heights per side: more than the pages' own render
 *  margin (150 %, PdfPage), so a page is a component before its raster is wanted. */
export const MOUNT_SCREENS = 2;
/** Viewport height assumed while the viewer is hidden (it has none then). */
const FALLBACK_VIEW = 1000;

/** The zoom that fits a page of `pageWidth` (pt) into a column `columnWidth` px wide, padding included. */
export function fitWidthScale(columnWidth: number, pageWidth: number): number {
    return (columnWidth - 2 * COLUMN_PAD) / pageWidth;
}

/** The on-screen box of a page (px): what PdfPage reserves before and after its proxy arrives. */
export function pageBox(size: PageSize, scale: number): { w: number; h: number } {
    return { w: Math.floor(size.width * scale), h: Math.floor(size.height * scale) };
}

/**
 * Top edge of every page in the column (px), plus one entry past the last page (the column's
 * content height without the bottom padding). `tops[n - 1]` is page n's top.
 */
export function pageTops(count: number, sizeOf: (n: number) => PageSize, scale: number): Float64Array {
    const tops = new Float64Array(count + 1);
    let y = COLUMN_PAD;
    for (let n = 1; n <= count; n++) {
        tops[n - 1] = y;
        y += pageBox(sizeOf(n), scale).h + PAGE_GAP;
    }
    tops[count] = count ? y - PAGE_GAP : y;
    return tops;
}

/** Total scroll height of the column (px). */
export function columnHeight(tops: Float64Array): number {
    return tops[tops.length - 1] + COLUMN_PAD;
}

/** The page (1-based) whose box holds `y`, or the nearest one; 1 for an empty document. */
export function pageAt(tops: Float64Array, y: number): number {
    const count = tops.length - 1;
    let lo = 1;
    let hi = count;
    while (lo < hi) {
        const mid = (lo + hi + 1) >> 1;
        if (tops[mid - 1] <= y) lo = mid;
        else hi = mid - 1;
    }
    return Math.max(1, lo);
}

/** The pages (1-based, inclusive) to mount for a viewport at `top` of height `height`. */
export function mountRange(tops: Float64Array, top: number, height: number): { from: number; to: number } {
    const count = tops.length - 1;
    if (!count) return { from: 1, to: 0 };
    const view = height > 0 ? height : FALLBACK_VIEW;
    const margin = view * MOUNT_SCREENS;
    return { from: pageAt(tops, top - margin), to: pageAt(tops, top + view + margin) };
}
