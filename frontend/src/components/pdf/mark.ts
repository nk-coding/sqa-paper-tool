/**
 * A passage of the manuscript's source marked in its compiled PDF (the selected margin item, the
 * claim in Verify mode): the SyncTeX boxes per page, the passage's text and the tone of the item. `nonce` changes when
 * the selection changes (not when a new build only moves the boxes): the viewer scrolls to the
 * mark once per nonce, and only if it is off-screen.
 */
import type { PageRects } from "@/lib/synctex";

/** The margin item kinds, and `cursor`: the editor line sent to the PDF ("Show this line in the PDF");
 *  `current`: the selected item over its own coloured mark (Verify's PDF with every claim marked, ADR 9), a ring. */
export type MarkTone = "thread" | "claim" | "suggestion" | "cursor" | "current";

export interface PdfMark {
    /** SyncTeX boxes of the passage per page: where to look, and the fallback mark. */
    pages: PageRects[];
    /** The passage's text runs (`passageSegments` of its LaTeX), matched in the text layer. */
    segments: string[];
    tone: MarkTone;
    nonce: number;
    /** `pages` are the passage's own rects (from the build's positions, lib/positions): painted as
     *  they are, trimmed to the text on each line, without word matching. */
    exact?: boolean;
    /** The item mark (`items` of the viewer) this mark rings: that mark drops its own underline. */
    rings?: string;
}

/** How long after the reader's own wheel/drag/touch/key a mark does not move the PDF. */
export const READER_GRACE_MS = 1000;

/**
 * Where to scroll so a mark spanning `top`..`bottom` (pixels in the scroller's content) is seen in
 * a viewport at `scrollTop` with height `height`; null if it is already fully visible. A passage
 * taller than most of the viewport starts near the top, a shorter one is centred.
 */
export function markScrollTarget(span: { top: number; bottom: number }, scrollTop: number, height: number): number | null {
    if (span.top >= scrollTop && span.bottom <= scrollTop + height) return null;
    return markPlace(span, height);
}

/** The scroll position that shows a mark well: centred, or a tall one from its top. */
export function markPlace(span: { top: number; bottom: number }, height: number): number {
    const tall = span.bottom - span.top > height * 0.8;
    const target = tall ? span.top - 24 : (span.top + span.bottom) / 2 - height / 2;
    return Math.max(0, Math.round(target));
}

/** The first page's span of a mark in PDF points (top-left origin), or null without boxes. */
export function firstSpan(mark: PdfMark): { page: number; top: number; bottom: number } | null {
    const first = mark.pages.find((p) => p.rects.length);
    if (!first) return null;
    return {
        page: first.page,
        top: Math.min(...first.rects.map((r) => r[1])),
        bottom: Math.max(...first.rects.map((r) => r[3])),
    };
}

/**
 * A review item's passage marked faintly in the PDF while the review rail is open beside it (ADR 5
 * §6.1): like `PdfMark`, keyed by the item, without a nonce (it never scrolls the PDF).
 */
export interface ItemMark {
    key: string;
    pages: PageRects[];
    segments: string[];
    tone: MarkTone;
    exact?: boolean;
    /** A colour (CSS colour or `var(--…)`) over the tone's: a claim's state in Verify's PDF with every claim marked (ADR 9). */
    color?: string;
    /** `coverage`: a shade stronger than the rail's faint marks (Verify's PDF with every claim marked, ADR 9);
     *  `statement`: the same with a dashed underline (an unsupported sentence). */
    look?: ItemLook;
}

export type ItemLook = "coverage" | "statement";

/** An item mark's part on one page, as `PdfPage` paints it. */
export interface PageItemMark {
    key: string;
    rects: number[][];
    tone: MarkTone;
    segments: readonly string[];
    exact?: boolean;
    color?: string;
    look?: ItemLook;
}

/** The item marks of every page that has some (pages without boxes are left out). */
export function itemMarksByPage(marks: readonly ItemMark[]): Map<number, PageItemMark[]> {
    const out = new Map<number, PageItemMark[]>();
    for (const m of marks) for (const p of m.pages) {
        if (!p.rects.length) continue;
        const list = out.get(p.page) ?? [];
        list.push({ key: m.key, rects: p.rects, tone: m.tone, segments: m.segments, exact: m.exact, color: m.color, look: m.look });
        out.set(p.page, list);
    }
    return out;
}

/** A painted box of an item mark (layer pixels). */
export interface MarkHit {
    key: string;
    box: { left: number; top: number; right: number; bottom: number };
}

/**
 * The item under the point (layer pixels), or null: of the boxes containing it, the smallest, so a
 * comment on a few words inside a claim's sentence is reachable.
 */
export function markKeyAt(hits: readonly MarkHit[], x: number, y: number): string | null {
    let best: MarkHit | null = null;
    let bestArea = Infinity;
    for (const h of hits) {
        const { left, top, right, bottom } = h.box;
        if (x < left || x > right || y < top || y > bottom) continue;
        const area = (right - left) * (bottom - top);
        if (area < bestArea) [best, bestArea] = [h, area];
    }
    return best?.key ?? null;
}
