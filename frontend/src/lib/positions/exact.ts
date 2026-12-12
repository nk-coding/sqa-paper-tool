/**
 * Exact mark rectangles from a passage's start and end position (the server's position build, see
 * load.ts) and the typeset lines SyncTeX knows: on the first line from the start's x to the line's
 * end, every line in between whole, on the last line from its start to the end's x — each clipped to
 * the line box (the text column). Lines are the outermost hboxes holding SyncTeX records of the
 * passage's source lines; when the last line has none (its text sits in a macro argument that TeX
 * filed under the argument's closing line), the next recorded line's boxes count too. The positions
 * decide what is marked, SyncTeX only where lines begin and end.
 *
 * Reading order on a page: a line entirely left of another comes first (columns), otherwise the
 * higher one. Rects are PDF points, top-left origin, `[x0, y0, x1, y1]` grouped by page like
 * `forwardSearchRange`. Null when a position is on no known line (the caller falls back).
 */
import { findInput, type Block, type PageRects, type PdfSyncObject } from "@/lib/synctex";
import type { PdfPos } from "./load";

/** Descenders hang below a box's baseline; synctex gives the box's height only (as range.ts). */
const DESCENT = 0.25;
/** How far a range without records of its own looks ahead (as range.ts). */
const ARGUMENT_REACH = 40;
/** Slack when finding the line of a position (points). */
const SLACK = 2;

export interface TypesetLine {
    page: number;
    left: number;
    right: number;
    top: number;
    bottom: number;
    baseline: number;
}

/** The typeset line a record sits in: its outermost horizontal box (an \mbox inside a line is not one). */
function lineBox(b: Block): Block | null {
    let box = b.parent as Block | undefined;
    if (!box || box.type !== "horizontal") return null;
    while (box.parent && (box.parent as Block).type === "horizontal") box = box.parent as Block;
    return box;
}

function lastRecorded(lines: PdfSyncObject["blockNumberLine"][string], from: number, to: number): number {
    const has = (n: number) => Object.values(lines[n] ?? {}).some((blocks) => blocks.length);
    if (has(to)) return to;
    for (let n = to + 1; n <= to + ARGUMENT_REACH; n++) if (has(n)) return n;
    return Math.max(from, to);
}

/** The typeset lines holding text of source lines `from`..`to` of `path`. */
export function typesetLines(sync: PdfSyncObject, path: string, from: number, to: number): TypesetLine[] {
    const input = findInput(sync, path);
    if (input === undefined) return [];
    const byLine = sync.blockNumberLine[input];
    const { x: ox, y: oy } = sync.offset;
    const boxes = new Set<Block>();
    for (let n = from; n <= lastRecorded(byLine, from, to); n++) {
        for (const blocks of Object.values(byLine[n] ?? {})) for (const b of blocks) {
            const box = lineBox(b);
            if (box && (box.width ?? 0) > 0) boxes.add(box);
        }
    }
    return [...boxes].map((box) => {
        const baseline = box.bottom + oy;
        const height = Math.max(box.height, 4);
        const left = box.left + ox;
        return { page: box.page, left, right: left + (box.width ?? 0), top: baseline - height, bottom: baseline + height * DESCENT, baseline };
    });
}

/** Reading order: page, then columns left to right, then top to bottom. */
export function readingOrder(a: TypesetLine, b: TypesetLine): number {
    if (a.page !== b.page) return a.page - b.page;
    if (a.right <= b.left) return -1;
    if (b.right <= a.left) return 1;
    return a.baseline - b.baseline;
}

/** The line a position sits on: same page, baseline within the line's height, x inside it. */
export function lineOf(lines: TypesetLine[], p: PdfPos): TypesetLine | null {
    let best: TypesetLine | null = null;
    for (const l of lines) {
        if (l.page !== p.page || p.x < l.left - SLACK || p.x > l.right + SLACK) continue;
        const dy = Math.abs(l.baseline - p.y);
        if (dy <= Math.max(SLACK, (l.bottom - l.top) * 0.4) && (!best || dy < Math.abs(best.baseline - p.y))) best = l;
    }
    return best;
}

/** One line's rect around a position pair on it when SyncTeX has no box there (uses `h`). */
function bareLine(start: PdfPos, end: PdfPos): PageRects[] | null {
    if (start.page !== end.page || Math.abs(start.y - end.y) > 1 || end.x <= start.x) return null;
    const h = Math.max(start.h, 4);
    return [{ page: start.page, rects: [[start.x, start.y - 0.75 * h, end.x, start.y + 0.25 * h]] }];
}

/**
 * The exact rects of the passage `start`..`end` (positions) whose source is lines `from`..`to` of
 * `path`, or null when a position lies on no typeset line of it.
 */
export function exactPages(sync: PdfSyncObject, path: string, from: number, to: number, start: PdfPos, end: PdfPos): PageRects[] | null {
    const lines = typesetLines(sync, path, from, to);
    const first = lineOf(lines, start);
    const last = lineOf(lines, end);
    if (!first || !last) return bareLine(start, end);
    if (readingOrder(first, last) > 0 || (first === last && end.x <= start.x)) return null;
    const picked = lines.filter((l) => readingOrder(l, first) >= 0 && readingOrder(l, last) <= 0).sort(readingOrder);
    const pages = new Map<number, number[][]>();
    for (const l of picked) {
        const x0 = l === first ? Math.max(l.left, start.x) : l.left;
        const x1 = l === last ? Math.min(l.right, end.x) : l.right;
        if (x1 <= x0) continue;
        const list = pages.get(l.page) ?? [];
        list.push([x0, l.top, x1, l.bottom]);
        pages.set(l.page, list);
    }
    return pages.size ? [...pages.entries()].sort((a, b) => a[0] - b[0]).map(([page, rects]) => ({ page, rects })) : null;
}
