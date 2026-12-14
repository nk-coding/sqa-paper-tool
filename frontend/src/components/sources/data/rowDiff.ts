/**
 * The row diff of two CSV/TSV versions: rows matched by their content (a longest common subsequence
 * between the common head and tail), a removed row directly followed by an added one shown as one
 * changed row with its changed cells; long runs of equal rows folded to a little context. Cells are
 * compared by column name, so a moved column changes nothing.
 */
import type { TableRow } from "./tableRows";

export type DiffRow =
    | { op: "same" | "changed"; a: TableRow; b: TableRow; changed: number[] }
    | { op: "removed"; a: TableRow }
    | { op: "added"; b: TableRow }
    | { op: "skip"; n: number };

/** Middles larger than this (rows × rows) are not aligned: all removed, then all added. */
const MAX_CELLS = 4_000_000;
const CONTEXT = 2;

const keyOf = (r: TableRow) => r.cells.join("\u001f");

/** Pairs of equal rows (indices into `a` and `b`) by a longest common subsequence. */
function lcsPairs(a: string[], b: string[]): [number, number][] {
    const n = a.length;
    const m = b.length;
    if (!n || !m || n * m > MAX_CELLS) return [];
    const len = new Uint32Array((n + 1) * (m + 1));
    for (let i = n - 1; i >= 0; i--) {
        for (let j = m - 1; j >= 0; j--) {
            const at = i * (m + 1) + j;
            len[at] = a[i] === b[j] ? len[at + m + 2] + 1 : Math.max(len[at + m + 1], len[at + 1]);
        }
    }
    const out: [number, number][] = [];
    for (let i = 0, j = 0; i < n && j < m;) {
        if (a[i] === b[j]) out.push([i++, j++]);
        else if (len[(i + 1) * (m + 1) + j] >= len[i * (m + 1) + j + 1]) i++;
        else j++;
    }
    return out;
}

/** Cells of `b` (indices in `hb`) whose value differs from the cell of the same column name in `a`. */
export function changedCells(a: TableRow, b: TableRow, ha: readonly string[], hb: readonly string[]): number[] {
    return hb.map((_, j) => j).filter((j) => {
        const i = ha.indexOf(hb[j]);
        return (i < 0 ? undefined : a.cells[i]) !== b.cells[j];
    });
}

/** Removed rows followed by added rows become changed rows, pairwise. */
function pairUp(ops: DiffRow[], ha: readonly string[], hb: readonly string[]): DiffRow[] {
    const out: DiffRow[] = [];
    for (let k = 0; k < ops.length;) {
        const removed: TableRow[] = [];
        const added: TableRow[] = [];
        while (k < ops.length && ops[k].op === "removed") removed.push((ops[k++] as { a: TableRow }).a);
        while (k < ops.length && ops[k].op === "added") added.push((ops[k++] as { b: TableRow }).b);
        if (!removed.length && !added.length) {
            out.push(ops[k++]);
            continue;
        }
        const pairs = Math.min(removed.length, added.length);
        for (let p = 0; p < pairs; p++) out.push({ op: "changed", a: removed[p], b: added[p], changed: changedCells(removed[p], added[p], ha, hb) });
        removed.slice(pairs).forEach((a) => out.push({ op: "removed", a }));
        added.slice(pairs).forEach((b) => out.push({ op: "added", b }));
    }
    return out;
}

/** Runs of equal rows longer than their context fold into one `skip` row (`context` rows stay next to
 *  each change). */
export function foldSame(rows: DiffRow[], context = CONTEXT): DiffRow[] {
    const out: DiffRow[] = [];
    for (let k = 0; k < rows.length;) {
        if (rows[k].op !== "same") {
            out.push(rows[k++]);
            continue;
        }
        let end = k;
        while (end < rows.length && rows[end].op === "same") end++;
        const before = k > 0 ? context : 0;
        const after = end < rows.length ? context : 0;
        if (end - k > before + after + 1) out.push(...rows.slice(k, k + before), { op: "skip", n: end - k - before - after }, ...rows.slice(end - after, end));
        else out.push(...rows.slice(k, end));
        k = end;
    }
    return out;
}

export function diffRows(a: TableRow[], b: TableRow[], ha: readonly string[], hb: readonly string[]): DiffRow[] {
    const ka = a.map(keyOf);
    const kb = sameHeader(ha, hb) ? b.map(keyOf) : b.map((r) => keyOf({ no: r.no, cells: ha.map((name) => r.cells[hb.indexOf(name)] ?? "") }));
    let head = 0;
    while (head < a.length && head < b.length && ka[head] === kb[head]) head++;
    let tail = 0;
    while (tail < a.length - head && tail < b.length - head && ka[a.length - 1 - tail] === kb[b.length - 1 - tail]) tail++;
    const same = (i: number, j: number): DiffRow => ({ op: "same", a: a[i], b: b[j], changed: [] });
    const ops: DiffRow[] = [];
    for (let i = 0; i < head; i++) ops.push(same(i, i));
    let i = head;
    let j = head;
    for (const [pi, pj] of lcsPairs(ka.slice(head, a.length - tail), kb.slice(head, b.length - tail))) {
        while (i < head + pi) ops.push({ op: "removed", a: a[i++] });
        while (j < head + pj) ops.push({ op: "added", b: b[j++] });
        ops.push(same(i++, j++));
    }
    while (i < a.length - tail) ops.push({ op: "removed", a: a[i++] });
    while (j < b.length - tail) ops.push({ op: "added", b: b[j++] });
    for (let t = tail; t > 0; t--) ops.push(same(a.length - t, b.length - t));
    return foldSame(pairUp(ops, ha, hb));
}

function sameHeader(ha: readonly string[], hb: readonly string[]): boolean {
    return ha.length === hb.length && ha.every((h, i) => h === hb[i]);
}
