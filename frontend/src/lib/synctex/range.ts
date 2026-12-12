/**
 * Forward search over a source range (several lines): the boxes of every typeset line that
 * holds text from lines `from`..`to` of one input, grouped by page. Built on the same
 * synctex index as the one-line {@link forwardSearch}; used to mark an annotation's passage
 * (review margin, Verify mode) in the compiled PDF.
 *
 * SyncTeX knows source lines, not characters (a paragraph is often one source line), so these
 * boxes are the passage's region: one per typeset line, cut at the first and last record of the
 * range where a typeset line also holds other source lines. The PDF page finds the words inside
 * the region (components/pdf/passageMatch) and falls back to these boxes when it cannot.
 * Rects are PDF points, top-left origin, `[x0, y0, x1, y1]` (what the PDF viewer paints).
 */
import { findInput, forwardSearch } from "./locate";
import type { Block, PdfSyncObject } from "./synctexjs";

export interface PageRects {
    page: number;
    rects: number[][];
}

/** Descenders hang below a box's baseline; synctex gives the box's height only. */
const DESCENT = 0.25;

/** Height of a line whose elements sit directly in a vertical box (no hbox of their own). */
const BARE_LINE_HEIGHT = 9;

/** A typeset line: an hbox, or for elements directly in a vbox, their baseline in that box. */
function lineKey(b: Block): Block | string {
    const box = b.parent as Block;
    return box.type === "horizontal" ? box : `${b.page}:${b.bottom}:${box.left}`;
}

/** The elements of lines `from`..`to`, grouped by the typeset line they sit in. */
function elementsByLine(sync: PdfSyncObject, input: string, from: number, to: number): Map<Block | string, Block[]> {
    const lpb = sync.blockNumberLine[input];
    const out = new Map<Block | string, Block[]>();
    for (let line = from; line <= to; line++) {
        for (const blocks of Object.values(lpb[line] ?? {})) {
            for (const b of blocks) {
                const key = lineKey(b);
                const list = out.get(key);
                if (list) list.push(b);
                else out.set(key, [b]);
            }
        }
    }
    return out;
}

/** The part of one typeset line taken by `inside` (elements of the range). */
function boxRect(box: Block, inside: Block[], inRange: (b: Block) => boolean): number[] {
    const lefts = inside.map((b) => b.left);
    const first = Math.min(...lefts);
    const last = Math.max(...inside.map((b) => b.left + (b.width ?? 0)));
    const horizontal = box.type === "horizontal" && (box.width ?? 0) > 0;
    const outside = horizontal ? (box.elements ?? []).filter((b) => !inRange(b)) : [];
    const left = !horizontal || outside.some((b) => b.left < first) ? first : box.left;
    const after = outside.filter((b) => b.left > last).map((b) => b.left);
    const boxRight = horizontal ? box.left + (box.width ?? 0) : last;
    const right = after.length ? Math.min(...after) : Math.max(boxRight, last);
    const height = horizontal ? Math.max(box.height, 4) : BARE_LINE_HEIGHT;
    const bottom = Math.max(...inside.map((b) => b.bottom));
    return [left, bottom - height, Math.max(right, left + 4), bottom + height * DESCENT];
}

/** How far a range without records of its own looks ahead for the line TeX filed its text under. */
const ARGUMENT_REACH = 40;

/**
 * The last line of a range, moved forward when no line of it has records: TeX typesets a macro
 * argument (`\textcolor{black}{…}`, `\textbf{…}` over several lines) only once it has read it,
 * so SyncTeX files the whole argument's text under its closing line, and the lines before have
 * none. The next line with records holds the range's text; the word match finds it inside.
 */
function recordedEnd(lpb: PdfSyncObject["blockNumberLine"][string], from: number, last: number): number {
    const has = (line: number) => Object.values(lpb[line] ?? {}).some((blocks) => blocks.length);
    for (let line = from; line <= last; line++) if (has(line)) return last;
    for (let line = last + 1; line <= last + ARGUMENT_REACH; line++) if (has(line)) return line;
    return last;
}

/**
 * PDF boxes of source lines `from`..`to` (1-based, inclusive) of `path`, by page in page order.
 * Lines whose text TeX filed under a later line (inside a macro argument) take that line's boxes;
 * a range without boxes at all (a comment, a blank line) falls back to the one-line forward
 * search at `from`; an input the document does not know gives `[]`.
 */
export function forwardSearchRange(sync: PdfSyncObject, path: string, from: number, to: number): PageRects[] {
    const input = findInput(sync, path);
    if (input === undefined) return [];
    const last = recordedEnd(sync.blockNumberLine[input], from, Math.max(from, to));
    const inRange = (b: Block) => b.file?.path === input && b.line >= from && b.line <= last;
    const { x: ox, y: oy } = sync.offset;
    const pages = new Map<number, number[][]>();
    for (const inside of elementsByLine(sync, input, from, last).values()) {
        const [x0, y0, x1, y1] = boxRect(inside[0].parent as Block, inside, inRange);
        const page = inside[0].page;
        const list = pages.get(page) ?? [];
        list.push([x0 + ox, y0 + oy, x1 + ox, y1 + oy]);
        pages.set(page, list);
    }
    if (!pages.size) {
        const pos = forwardSearch(sync, path, from);
        return pos ? [{ page: pos.page, rects: [pos.rect] }] : [];
    }
    return [...pages.entries()]
        .sort((a, b) => a[0] - b[0])
        .map(([page, rects]) => ({ page, rects: rects.sort((a, b) => a[1] - b[1] || a[0] - b[0]) }));
}

/** 1-based first and last line of the character range `from`..`to` (end exclusive) of `text`. */
export function lineSpan(text: string, from: number, to: number): { from: number; to: number } {
    const start = Math.max(0, Math.min(from, text.length));
    const end = Math.max(start, Math.min(to, text.length));
    const lineAt = (offset: number) => {
        let n = 1;
        for (let i = text.indexOf("\n"); i >= 0 && i < offset; i = text.indexOf("\n", i + 1)) n++;
        return n;
    };
    const first = lineAt(start);
    // A range that ends right after a line break does not reach into the next line.
    return { from: first, to: end > start ? lineAt(end - 1) : first };
}
