/**
 * A passage of the manuscript's source marked in its compiled PDF (the selected margin item, the
 * claim in Verify mode): the SyncTeX boxes per page, the passage's text and the tone of the item. `nonce` changes when
 * the selection changes (not when a new build only moves the boxes): the viewer scrolls to the
 * mark once per nonce, and only if it is off-screen.
 */
import type { PageRects } from "@/lib/synctex";

/** The margin item kinds, and `cursor`: the editor line sent to the PDF ("Show this line in the PDF"). */
export type MarkTone = "thread" | "claim" | "suggestion" | "cursor";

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
