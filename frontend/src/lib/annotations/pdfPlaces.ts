/**
 * Where the review items sit in the compiled PDF, for the PDF layout's rail (ADR 5 §2). Pure.
 *
 * Exact first: the build's positions record every anchored passage by its anchor id (the server's
 * position build, docs/develop/compile.md), so an item is placed without its source text. Without
 * one (an item newer than the build, positions pending or unavailable), the SyncTeX boxes of the
 * anchor's source lines place it; that needs the file's text. An item placed neither way is not
 * in the PDF (a file the build does not typeset, a passage it dropped) and is listed apart.
 */
import type { Anchor } from "./types";
import type { BuildPositions } from "@/lib/positions/load";
import { positionIndex } from "@/lib/positions/load";
import { forwardSearchRange, lineSpan, type PdfSyncObject } from "@/lib/synctex";

/** The top of an item's first line in the PDF: page (1-based) and PDF points from its top-left. */
export interface PdfPlace {
    page: number;
    top: number;
    x: number;
    /** From the build's positions (else from SyncTeX boxes). */
    exact: boolean;
}

export interface PlaceSources {
    positions: BuildPositions | null;
    sync: PdfSyncObject | null;
    /** The file's current text (null: not known); the anchor's offsets are into it. */
    textOf(fileId: string): string | null;
}

/** Where `anchor` (its passage `range`, else its saved offsets) sits in the PDF, or null. */
export function placeOf(anchor: Anchor, src: PlaceSources, range?: { from: number; to: number } | null): PdfPlace | null {
    if (anchor.state === "orphaned" || !anchor.file_id || !anchor.path) return null;
    const item = src.positions?.status === "ready" ? positionIndex(src.positions).item(anchor.id) : null;
    if (item) return { page: item.start.page, top: Math.max(0, item.start.y - item.start.h), x: item.start.x, exact: true };
    const text = src.sync ? src.textOf(anchor.file_id) : null;
    if (!src.sync || text === null) return null;
    const lines = lineSpan(text, range?.from ?? anchor.start, range?.to ?? anchor.end);
    const first = forwardSearchRange(src.sync, anchor.path, lines.from, lines.to)[0];
    if (!first?.rects.length) return null;
    const rect = first.rects.reduce((a, b) => (b[1] < a[1] ? b : a));
    return { page: first.page, top: rect[1], x: rect[0], exact: false };
}

/** Reading order in the PDF: page, then line, then the start along it. */
export function comparePlaces(a: PdfPlace, b: PdfPlace): number {
    return a.page - b.page || a.top - b.top || a.x - b.x;
}

/** The top of `place` in the viewer's page column (px): its page's top plus its offset at `scale`. */
export function placeTop(place: PdfPlace, pageTops: ArrayLike<number>, scale: number): number | null {
    const pageTop = pageTops[place.page - 1];
    return pageTop === undefined ? null : pageTop + place.top * scale;
}
