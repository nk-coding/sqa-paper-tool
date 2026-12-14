import { describe, expect, it } from "vitest";
import { diffRows, foldSame, type DiffRow } from "./rowDiff";

/**
 * The CSV row diff (docs/guide/sources.md#data): equal rows are matched by content (an inserted row
 * shifts nothing), a row edited in place shows as one changed row with its changed cells, cells are
 * compared by column name (a moved column changes nothing), and long equal runs fold to context.
 */
const rows = (...cells: string[][]) => cells.map((c, i) => ({ no: i + 1, cells: c }));
const ops = (d: DiffRow[]) => d.map((r) => r.op);

describe("the CSV row diff", () => {
    it("finds an inserted, a removed and an edited row", () => {
        const a = rows(["a", "1"], ["b", "2"], ["c", "3"], ["d", "4"]);
        const b = rows(["a", "1"], ["x", "9"], ["b", "2"], ["c", "30"], ["d", "4"]);
        const d = diffRows(a, b, ["k", "v"], ["k", "v"]);
        expect(ops(d)).toEqual(["same", "added", "same", "changed", "same"]);
        const changed = d[3] as Extract<DiffRow, { changed: number[] }>;
        expect([changed.a.no, changed.b.no, changed.changed]).toEqual([3, 4, [1]]);
        expect(ops(diffRows(a, rows(["a", "1"], ["d", "4"]), ["k", "v"], ["k", "v"]))).toEqual(["same", "removed", "removed", "same"]);
    });

    it("compares cells by column name", () => {
        const a = rows(["a", "1"], ["b", "2"]);
        const b = rows(["1", "a"], ["2", "b!"]);
        const d = diffRows(a, b, ["k", "v"], ["v", "k"]);
        expect(ops(d)).toEqual(["same", "changed"]);
        expect((d[1] as Extract<DiffRow, { changed: number[] }>).changed).toEqual([1]);
    });

    it("folds long runs of equal rows to two rows of context around a change", () => {
        const a = rows(...Array.from({ length: 20 }, (_, i) => [`r${i}`]));
        const b = rows(...Array.from({ length: 20 }, (_, i) => [i === 10 ? "new" : `r${i}`]));
        const d = diffRows(a, b, ["k"], ["k"]);
        expect(ops(d)).toEqual(["skip", "same", "same", "changed", "same", "same", "skip"]);
        expect(d[0]).toEqual({ op: "skip", n: 8 });
        expect(foldSame(diffRows(a, a, ["k"], ["k"]))).toEqual([{ op: "skip", n: 20 }]);
    });
});
