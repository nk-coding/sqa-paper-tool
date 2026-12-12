/*
 * Forward (source → PDF) and inverse (PDF → source) SyncTeX search.
 *
 * Ported from LaTeX Workshop (https://github.com/James-Yu/LaTeX-Workshop),
 * src/locate/synctex/worker.ts and the column refinement of src/locate/synctex.ts.
 *
 * The MIT License (MIT)
 *
 * Copyright (c) 2016 James Yu
 *
 * Permission is hereby granted, free of charge, to any person obtaining a copy
 * of this software and associated documentation files (the "Software"), to deal
 * in the Software without restriction, including without limitation the rights
 * to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
 * copies of the Software, and to permit persons to whom the Software is
 * furnished to do so, subject to the following conditions:
 *
 * The above copyright notice and this permission notice shall be included in all
 * copies or substantial portions of the Software.
 *
 * THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
 * IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
 * FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
 * AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
 * LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
 * OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
 * SOFTWARE.
 *
 * Changes: no file system (paths in the synctex file are project-relative and are
 * matched against project paths), no iconv, the forward result also carries the
 * rectangle of the line's boxes for highlighting. Coordinates are PDF points with
 * a top-left origin (what the PDF viewer's `rects` expect).
 */
import type { Block, LinePageBlocks, PdfSyncObject } from "./synctexjs";

export class Rectangle {
    readonly top: number;
    readonly bottom: number;
    readonly left: number;
    readonly right: number;

    constructor(top: number, bottom: number, left: number, right: number) {
        this.top = top;
        this.bottom = bottom;
        this.left = left;
        this.right = right;
    }

    include(r: Rectangle): boolean {
        return this.left <= r.left && this.right >= r.right && this.bottom >= r.bottom && this.top <= r.top;
    }

    distanceFromCenter(x: number, y: number): number {
        return Math.hypot((this.left + this.right) / 2 - x, (this.bottom + this.top) / 2 - y);
    }
}

/** Blocks with boxes inside, kerns and rules carry no position of their own (synctex_parser.c). */
function skipped(b: Block): boolean {
    return b.elements !== undefined || b.type === "k" || b.type === "r";
}

export function blockRect(b: Block): Rectangle {
    return new Rectangle(b.bottom - b.height, b.bottom, b.left, b.width ? b.left + b.width : b.left);
}

export function blocksRect(blocks: Block[]): Rectangle {
    let top = 2e16, bottom = 0, left = 2e16, right = 0;
    for (const b of blocks) {
        if (skipped(b)) continue;
        bottom = Math.max(b.bottom, bottom);
        top = Math.min(b.bottom - b.height, top);
        left = Math.min(b.left, left);
        if (b.width !== undefined) right = Math.max(b.left + b.width, right);
    }
    return new Rectangle(top, bottom, left, right);
}

function blocksOf(linePageBlocks: LinePageBlocks, line: number): Block[] {
    const pages = Object.keys(linePageBlocks[line] ?? {});
    return pages.length ? linePageBlocks[line][Number(pages[0])] : [];
}

/** "./a/b.tex", "/work/./a/b.tex" → "a/b.tex"-comparable form. */
export function normalizeSyncPath(p: string): string {
    return p.replace(/\\/g, "/").replace(/\/\.\//g, "/").replace(/^\.\//, "").replace(/\/{2,}/g, "/");
}

/** The synctex input name of a project path (exact, else the one ending in "/<path>"). */
export function findInput(sync: PdfSyncObject, path: string): string | undefined {
    const inputs = Object.keys(sync.blockNumberLine);
    const want = normalizeSyncPath(path);
    return inputs.find((i) => normalizeSyncPath(i) === want) ?? inputs.find((i) => normalizeSyncPath(i).endsWith(`/${want}`));
}

export interface PdfPosition {
    page: number;
    x: number;
    y: number;
    /** [x0, y0, x1, y1], PDF points, top-left origin. */
    rect: [number, number, number, number];
}

/** A rectangle wide enough to see: a box without width becomes a band to the right. */
function visibleRect(c: Rectangle, ox: number, oy: number, bottom = c.bottom): PdfPosition["rect"] {
    const height = Math.max(c.bottom - c.top, 8);
    const right = c.right > c.left ? c.right : c.left + 200;
    return [c.left + ox, bottom - height + oy, right + ox, bottom + oy];
}

/** Source line → PDF position (LW `syncTeXToPDF`); interpolates between neighbouring lines. */
export function forwardSearch(sync: PdfSyncObject, path: string, line: number): PdfPosition | null {
    const input = findInput(sync, path);
    if (input === undefined) return null;
    const lpb = sync.blockNumberLine[input];
    const lines = Object.keys(lpb).map(Number).sort((a, b) => a - b);
    let i = lines.findIndex((x) => x >= line);
    if (i < 0) i = lines.length - 1;
    const { x: ox, y: oy } = sync.offset;
    const blocks1 = blocksOf(lpb, lines[i]);
    if (!blocks1.length) return null;
    const c1 = blocksRect(blocks1);
    if (i === 0 || lines[i] <= line) {
        return { page: blocks1[0].page, x: c1.left + ox, y: c1.bottom + oy, rect: visibleRect(c1, ox, oy) };
    }
    const line0 = lines[i - 1], line1 = lines[i];
    const c0 = blocksRect(blocksOf(lpb, line0));
    const bottom = c0.bottom < c1.bottom
        ? (c0.bottom * (line1 - line)) / (line1 - line0) + (c1.bottom * (line - line0)) / (line1 - line0)
        : c1.bottom;
    return { page: blocks1[0].page, x: c1.left + ox, y: bottom + oy, rect: visibleRect(c1, ox, oy, bottom) };
}

export interface SourcePosition {
    input: string;
    line: number;
}

/** PDF position (page, PDF points from the top-left) → source line (LW `syncTeXToTeX`). */
export function inverseSearch(sync: PdfSyncObject, page: number, x: number, y: number): SourcePosition | null {
    const x0 = x - sync.offset.x;
    const y0 = y - sync.offset.y;
    const best = { input: "", line: 0, dist: 2e16, rect: new Rectangle(0, 2e16, 0, 2e16) };
    for (const [input, lpb] of Object.entries(sync.blockNumberLine)) {
        for (const [lineNum, pageBlocks] of Object.entries(lpb)) {
            for (const block of pageBlocks[page] ?? []) {
                if (skipped(block)) continue;
                const rect = blockRect(block);
                const dist = rect.distanceFromCenter(x0, y0);
                if (best.rect.include(rect) || (dist < best.dist && !rect.include(best.rect))) {
                    Object.assign(best, { input, line: Number(lineNum), dist, rect });
                }
            }
        }
    }
    return best.input ? { input: normalizeSyncPath(best.input), line: best.line } : null;
}

function indexesOf(haystack: string, needle: string): number[] {
    const out: number[] = [];
    for (let i = haystack.indexOf(needle); i >= 0; i = haystack.indexOf(needle, i + 1)) out.push(i);
    return out;
}

function bestColumn(matches: Map<number, number>): number {
    return [...matches.entries()].reduce((a, b) => (b[1] > a[1] ? b : a))[0];
}

/**
 * Column (0-based) in a source line where the clicked PDF text stands, from the text
 * before and after the click (LW `getColumnBySurroundingText`): grow the context until
 * one column is the unique best match; null if the text is not in the line.
 */
export function columnBySurroundingText(line: string, before: string, after: string): number | null {
    let previous = new Map<number, number>();
    for (let len = 5; len <= Math.max(before.length, after.length, 5); len++) {
        const b = before.slice(Math.max(0, before.length - len));
        const a = after.slice(0, len);
        const columns = [
            ...(b ? indexesOf(line, b).map((i) => i + b.length) : []),
            ...(a ? indexesOf(line, a) : []),
        ];
        const matches = new Map<number, number>();
        for (const c of columns) matches.set(c, (matches.get(c) ?? 0) + 1);
        const counts = [...matches.values()].sort((p, q) => q - p);
        if (counts.length > 1 && counts[0] === counts[1]) {
            previous = matches;
            continue;
        }
        if (counts.length) return bestColumn(matches);
        return previous.size ? bestColumn(previous) : null;
    }
    return previous.size ? bestColumn(previous) : null;
}
