/**
 * Which cards of the review margin are in the DOM (docs/develop/architecture.md, "Long PDFs and margins").
 * The layout (marginLayout.ts) places every item of the file — it is cheap and pure, and a card
 * far down still pushes the ones after it — but only the cards within the visible band and one
 * screen above and below it are rendered, plus the ones that must exist wherever they are (the
 * focused card, the draft, the one being re-attached or dropped on). Card heights not measured
 * yet are guessed; measured ones are kept per item and state (useCardHeights).
 */
import type { MarginItem, MarginPlacement } from "./marginLayout";

/** Screens rendered above and below the visible part of the margin. */
export const BAND_SCREENS = 1;

/** The band of document pixels to render, for a margin `height` px high whose document top is at `docTop` px. */
export function marginBand(docTop: number, height: number, screens = BAND_SCREENS): { top: number; bottom: number } {
    const h = Math.max(height, 1);
    return { top: -docTop - h * screens, bottom: -docTop + h * (1 + screens) };
}

/** The placements whose card overlaps `band`, and every one in `keep`, in layout order. */
export function cardsInBand(placed: readonly MarginPlacement[], band: { top: number; bottom: number }, keep: ReadonlySet<string>): MarginPlacement[] {
    return placed.filter((p) => keep.has(p.id) || (p.top + p.height >= band.top && p.top <= band.bottom));
}

/** Whether two item lists would lay out the same (ids, lines and heights in the same order). */
export function sameItems(a: readonly MarginItem[], b: readonly MarginItem[]): boolean {
    if (a.length !== b.length) return false;
    return a.every((x, i) => x.id === b[i].id && x.anchor === b[i].anchor && x.height === b[i].height);
}

/** Whether two card lists hold the same placements (by reference: the layout is memoised). */
export function samePlacements(a: readonly MarginPlacement[], b: readonly MarginPlacement[]): boolean {
    return a.length === b.length && a.every((p, i) => p === b[i]);
}
