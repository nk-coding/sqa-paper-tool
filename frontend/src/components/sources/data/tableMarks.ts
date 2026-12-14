/**
 * What a table selector marks in the grid, and the selector a click or key makes: a row number selects
 * the row (Shift: the rows from the anchor), a column header the column, a cell the cell.
 */
import { cellSelector, colSelector, columnIndex, parseTableSelector, rowsSelector } from "@/lib/sources/viewSelectors";

export interface TableMarks {
    /** Data rows marked (null: every row, a column selection). */
    rows: { start: number; end: number } | null;
    /** The column marked (-1: every column, a row selection). */
    col: number;
    /** Whether anything is marked. */
    any: boolean;
}

export function tableMarks(selector: string, header: readonly string[]): TableMarks {
    const sel = parseTableSelector(selector);
    if (!sel) return { rows: null, col: -1, any: false };
    const col = columnIndex(header, sel.col);
    return { rows: sel.rows, col, any: !!sel.rows || col >= 0 };
}

const inRows = (m: TableMarks, no: number) => !m.rows || (no >= m.rows.start && no <= m.rows.end);

/** A data cell (row `no`, 0-based column `c`) lies in the selection. */
export function cellMarked(m: TableMarks, no: number, c: number): boolean {
    return m.any && inRows(m, no) && (m.col < 0 || m.col === c);
}

/** The row number of row `no` is marked (a row selection covers it). */
export function rowMarked(m: TableMarks, no: number): boolean {
    return m.any && m.col < 0 && inRows(m, no);
}

/** Row `no` lies in the selection's rows (a cell's row too; a whole column touches no row). */
export function rowTouched(m: TableMarks, no: number): boolean {
    return m.any && !!m.rows && no >= m.rows.start && no <= m.rows.end;
}

/** The header of column `c` is marked (a column selection). */
export function colMarked(m: TableMarks, c: number): boolean {
    return m.any && !m.rows && m.col === c;
}

/** Where the grid's keyboard cursor is: row 0 = the header, column -1 = the row numbers. */
export interface GridCursor {
    row: number;
    col: number;
}

/** The selector the cursor (or a click there) selects; `anchor` extends a row selection (Shift). */
export function selectorAt(at: GridCursor, header: readonly string[], anchor: number | null = null): string {
    if (at.row <= 0) return at.col >= 0 ? colSelector(header, at.col) : "";
    if (at.col < 0) return rowsSelector(anchor ?? at.row, at.row);
    return cellSelector(header, at.row, at.col);
}

/** The cursor moved by a key within `rows` data rows and `cols` columns (null: not a moving key). */
export function moveCursor(at: GridCursor, key: string, rows: number, cols: number, page: number): GridCursor | null {
    const clamp = (r: number, c: number) => ({ row: Math.min(rows, Math.max(0, r)), col: Math.min(cols - 1, Math.max(-1, c)) });
    switch (key) {
        case "ArrowDown": return clamp(at.row + 1, at.col);
        case "ArrowUp": return clamp(at.row - 1, at.col);
        case "ArrowRight": return clamp(at.row, at.col + 1);
        case "ArrowLeft": return clamp(at.row, at.col - 1);
        case "PageDown": return clamp(at.row + page, at.col);
        case "PageUp": return clamp(at.row - page, at.col);
        case "Home": return clamp(at.row, -1);
        case "End": return clamp(at.row, cols - 1);
        default: return null;
    }
}
