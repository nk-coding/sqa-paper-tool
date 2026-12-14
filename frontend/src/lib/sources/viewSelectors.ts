/**
 * Selectors of the image and data viewers (ADR 2 §2), the frontend's half of `sources/address.py` and
 * the data/image resolvers: `rect:x0,y0,x1,y1` (whole pixels of the picture as people see it, top-left
 * origin, x1/y1 exclusive), `row:3` / `row:3-7`, `col:<name|n>`, `cell:<row>:<name|n>` (CSV/TSV data
 * rows, 1-based, the header is not a row) and `key:/rfc6901/pointer` (JSON; `key:` alone = the whole
 * document, written as no selector). Logs use the line selectors of `address.ts`.
 */

export interface Box {
    x0: number;
    y0: number;
    x1: number;
    y1: number;
}

const NUM = String.raw`(\d+(?:\.\d+)?)`;
const RECT = new RegExp(`^rect:${NUM},${NUM},${NUM},${NUM}$`);

/** The rectangle a selector names (fractions widened to whole pixels, as the server does), or null. */
export function parseRect(selector: string | null | undefined): Box | null {
    const m = RECT.exec(String(selector ?? "").trim());
    if (!m) return null;
    const [x0, y0, x1, y1] = m.slice(1).map(Number);
    if (x1 <= x0 || y1 <= y0) return null;
    return { x0: Math.floor(x0), y0: Math.floor(y0), x1: Math.ceil(x1), y1: Math.ceil(y1) };
}

/** The whole-pixel box spanned by two points inside an image of `width` × `height` (null: empty). */
export function boxBetween(a: { x: number; y: number }, b: { x: number; y: number }, width: number, height: number): Box | null {
    const clampX = (v: number) => Math.min(width, Math.max(0, v));
    const clampY = (v: number) => Math.min(height, Math.max(0, v));
    const x0 = Math.floor(clampX(Math.min(a.x, b.x)));
    const y0 = Math.floor(clampY(Math.min(a.y, b.y)));
    const x1 = Math.ceil(clampX(Math.max(a.x, b.x)));
    const y1 = Math.ceil(clampY(Math.max(a.y, b.y)));
    return x1 > x0 && y1 > y0 ? { x0, y0, x1, y1 } : null;
}

export function rectSelector(box: Box): string {
    return `rect:${box.x0},${box.y0},${box.x1},${box.y1}`;
}

/** The box moved by `dx`/`dy` (or, with `resize`, its right/bottom edge), kept inside the image. */
export function nudgeBox(box: Box, dx: number, dy: number, width: number, height: number, resize = false): Box {
    if (resize) {
        const x1 = Math.min(width, Math.max(box.x0 + 1, box.x1 + dx));
        const y1 = Math.min(height, Math.max(box.y0 + 1, box.y1 + dy));
        return { ...box, x1, y1 };
    }
    const w = box.x1 - box.x0;
    const h = box.y1 - box.y0;
    const x0 = Math.min(width - w, Math.max(0, box.x0 + dx));
    const y0 = Math.min(height - h, Math.max(0, box.y0 + dy));
    return { x0, y0, x1: x0 + w, y1: y0 + h };
}

// ── tables ─────────────────────────────────────────────────────────────────────────────────

/** A table selection: data rows `start..end` (null: every row) and one column (null: every column). */
export interface TableSelection {
    rows: { start: number; end: number } | null;
    col: string | number | null;
}

const ROWS = /^row:([1-9]\d*)(?:-([1-9]\d*))?$/;
const COL = /^col:(.+)$/;
const CELL = /^cell:([1-9]\d*):(.+)$/;

function colRefOf(value: string): string | number {
    const v = value.trim();
    return /^\d+$/.test(v) ? Number(v) : v;
}

export function parseTableSelector(selector: string | null | undefined): TableSelection | null {
    const sel = String(selector ?? "").trim();
    let m = ROWS.exec(sel);
    if (m) {
        const a = Number(m[1]);
        const b = Number(m[2] ?? m[1]);
        return { rows: { start: Math.min(a, b), end: Math.max(a, b) }, col: null };
    }
    if ((m = CELL.exec(sel))) return { rows: { start: Number(m[1]), end: Number(m[1]) }, col: colRefOf(m[2]) };
    if ((m = COL.exec(sel))) return { rows: null, col: colRefOf(m[1]) };
    return null;
}

/** The 0-based index of a column cited by number or name, as `table.column` finds it (-1: none). */
export function columnIndex(header: readonly string[], ref: string | number | null): number {
    if (ref === null) return -1;
    if (typeof ref === "number") {
        if (ref >= 1 && ref <= header.length) return ref - 1;
        ref = String(ref);
    }
    const exact = header.indexOf(ref);
    if (exact >= 0) return exact;
    const lowered = header.map((h) => h.toLowerCase());
    const hits = lowered.filter((h) => h === (ref as string).toLowerCase()).length;
    return hits === 1 ? lowered.indexOf(ref.toLowerCase()) : -1;
}

/** How a selector names column `index`: by its header name when that reads back as this column (not
 *  empty, padded, a number or a repeat of an earlier name), else by its 1-based number. */
export function columnRef(header: readonly string[], index: number): string {
    const name = header[index] ?? "";
    const usable = name !== "" && name === name.trim() && !/^\d+$/.test(name) && !/[\r\n]/.test(name) && header.indexOf(name) === index;
    return usable ? name : String(index + 1);
}

export function rowsSelector(a: number, b: number = a): string {
    const [start, end] = a <= b ? [a, b] : [b, a];
    return start === end ? `row:${start}` : `row:${start}-${end}`;
}

export function colSelector(header: readonly string[], index: number): string {
    return `col:${columnRef(header, index)}`;
}

export function cellSelector(header: readonly string[], row: number, index: number): string {
    return `cell:${row}:${columnRef(header, index)}`;
}

// ── JSON ───────────────────────────────────────────────────────────────────────────────────

/** The pointer of a `key:` selector ("" = the whole document; null: not a pointer). */
export function parsePointer(selector: string | null | undefined): string | null {
    const sel = String(selector ?? "").trim();
    if (!sel) return "";
    return sel.startsWith("key:") ? sel.slice(4) : null;
}

/** `key:<pointer>`, or no selector for the whole document. */
export function pointerSelector(pointer: string): string {
    return pointer ? `key:${pointer}` : "";
}

/** The pointers of a node's ancestors, root ("") first, the node itself not included. */
export function pointerAncestors(pointer: string): string[] {
    if (!pointer) return [];
    const parts = pointer.split("/").slice(1);
    return parts.map((_, i) => (i === 0 ? "" : `/${parts.slice(0, i).join("/")}`));
}

/** The unescaped last token of a pointer (`/a~1b` → `a/b`). */
export function pointerKey(pointer: string): string {
    const last = pointer.slice(pointer.lastIndexOf("/") + 1);
    return last.replace(/~1/g, "/").replace(/~0/g, "~");
}
