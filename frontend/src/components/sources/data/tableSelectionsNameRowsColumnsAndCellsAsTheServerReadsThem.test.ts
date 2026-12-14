import { afterEach, beforeAll, describe, expect, it } from "vitest";
import { defineComponent, h } from "vue";
import { TooltipProvider } from "reka-ui";
import { flushPromises, mount, type VueWrapper } from "@vue/test-utils";
import { createI18n } from "vue-i18n";
import { messages } from "@/i18n";
import type { SourcesApi } from "@/lib/sources/api";
import type { SourceBrief } from "@/lib/sources/types";
import { columnIndex, columnRef, parseTableSelector } from "@/lib/sources/viewSelectors";
import DataTable from "./DataTable.vue";
import { cellMarked, colMarked, moveCursor, rowMarked, selectorAt, tableMarks } from "./tableMarks";
import { blocksFor, BLOCK } from "./tableRows";

/**
 * The CSV/TSV grid (docs/guide/sources.md#data): a row number selects `row:n` (Shift: `row:a-b`), a
 * header `col:<name>`, a cell `cell:<row>:<name>`; a column goes by its name unless the name is empty,
 * padded, a number or a repeat of an earlier one (then by its 1-based number), so `table.column` reads
 * it back as the same column. Rows load in blocks as they scroll into view.
 */
let wrapper: VueWrapper | null = null;

// jsdom lays nothing out and has no scrollIntoView; the grid scrolls a cited column into view.
beforeAll(() => {
    Element.prototype.scrollIntoView ??= function scrollIntoView() {};
});
afterEach(() => {
    wrapper?.unmount();
    wrapper = null;
    document.body.innerHTML = "";
});

const HEADER = ["model", "f1", "", "2021", "F1 ", "model"];

describe("table selectors", () => {
    it("are parsed as the server parses them", () => {
        expect(parseTableSelector("row:7-3")).toEqual({ rows: { start: 3, end: 7 }, col: null });
        expect(parseTableSelector("col:f1")).toEqual({ rows: null, col: "f1" });
        expect(parseTableSelector("cell:4:2")).toEqual({ rows: { start: 4, end: 4 }, col: 2 });
        expect(parseTableSelector("L3")).toBeNull();
    });

    it("name a column by name when that reads back unambiguously, else by number", () => {
        expect(columnRef(HEADER, 0)).toBe("model");
        expect(columnRef(HEADER, 1)).toBe("f1");
        expect(columnRef(HEADER, 2)).toBe("3");
        expect(columnRef(HEADER, 3)).toBe("4");
        expect(columnRef(HEADER, 4)).toBe("5");
        expect(columnRef(HEADER, 5)).toBe("6");
        for (let i = 0; i < HEADER.length; i++) expect(columnIndex(HEADER, parseTableSelector(`col:${columnRef(HEADER, i)}`)!.col)).toBe(i);
        expect(columnIndex(["a", "b"], 2021)).toBe(-1);
        expect(columnIndex(["a", "2021"], 2021)).toBe(1);
        expect(columnIndex(["Model"], "model")).toBe(0);
    });

    it("mark the rows, the column or the cell they name", () => {
        const rows = tableMarks("row:2-3", HEADER);
        expect([1, 2, 3, 4].map((n) => rowMarked(rows, n))).toEqual([false, true, true, false]);
        expect(cellMarked(rows, 2, 4)).toBe(true);
        const col = tableMarks("col:model", HEADER);
        expect(colMarked(col, 0) && cellMarked(col, 999, 0) && !cellMarked(col, 1, 1) && !rowMarked(col, 1)).toBe(true);
        const cell = tableMarks("cell:5:model", HEADER);
        expect(cellMarked(cell, 5, 0) && !cellMarked(cell, 5, 1) && !rowMarked(cell, 5) && !colMarked(cell, 0)).toBe(true);
        expect(tableMarks("", HEADER).any).toBe(false);
    });

    it("come from the keyboard cursor: header = column, row numbers = rows, else the cell", () => {
        expect(selectorAt({ row: 0, col: 0 }, HEADER)).toBe("col:model");
        expect(selectorAt({ row: 9, col: -1 }, HEADER, 4)).toBe("row:4-9");
        expect(selectorAt({ row: 9, col: 1 }, HEADER)).toBe("cell:9:f1");
        expect(moveCursor({ row: 1, col: -1 }, "ArrowUp", 10, 5, 8)).toEqual({ row: 0, col: -1 });
        expect(moveCursor({ row: 9, col: 4 }, "PageDown", 10, 5, 8)).toEqual({ row: 10, col: 4 });
        expect(moveCursor({ row: 2, col: 4 }, "ArrowRight", 10, 5, 8)).toEqual({ row: 2, col: 4 });
        expect(moveCursor({ row: 2, col: 4 }, "x", 10, 5, 8)).toBeNull();
    });

    it("load the blocks the rows in view need", () => {
        expect(blocksFor(0, 10)).toEqual([0]);
        expect(blocksFor(BLOCK - 1, BLOCK + 1)).toEqual([0, 1]);
        expect(blocksFor(5, 5)).toEqual([]);
    });
});

function fakeApi(calls: { offset?: number; limit?: number }[]): SourcesApi {
    const rows = (offset: number, limit: number) =>
        Array.from({ length: Math.max(0, Math.min(limit, 1000 - offset)) }, (_, i) => ({ no: offset + i + 1, cells: [`m${offset + i + 1}`, "0.5"] }));
    return {
        content: async (_k: string, _v: string, _s: string | null, page: { offset?: number; limit?: number } = {}) => {
            calls.push(page);
            const offset = page.offset ?? 0;
            const limit = page.limit ?? 100;
            return {
                text: "", meta: {}, seq: 1,
                data: { type: "table", format: "csv", delimiter: ",", header: ["model", "f1"], columns: 2, rows_total: 1000, selection: { start: 1, end: 1000, cols: null }, offset, limit, rows: rows(offset, limit), more: offset + limit < 1000 },
            };
        },
    } as unknown as SourcesApi;
}

const SOURCE = { id: "s1", key: "results", kind: "data", format: "csv", name: "results.csv", settings: {} } as unknown as SourceBrief;

function mountTable(mode: "view" | "pick" | "focus", selector = "") {
    const calls: { offset?: number; limit?: number }[] = [];
    const i18n = createI18n({ legacy: false, locale: "en", messages, missingWarn: false, fallbackWarn: false });
    const props = { api: fakeApi(calls), source: SOURCE, version: "abcdef123456", head: true, selector, mode, editable: false };
    const Host = defineComponent(() => () => h(TooltipProvider, () => h(DataTable, props)));
    wrapper = mount(Host, { global: { plugins: [i18n] }, attachTo: document.body });
    return { calls, table: wrapper.findComponent(DataTable) as VueWrapper };
}

describe("the table grid", () => {
    it("selects a row, a row range, a column and a cell by clicking", async () => {
        const { calls, table } = mountTable("view");
        await flushPromises();
        expect(calls[0]).toEqual({ offset: 0, limit: BLOCK });
        await table.get('[data-row-no="2"] [data-row-head]').trigger("click");
        await table.get('[data-row-no="5"] [data-row-head]').trigger("click", { shiftKey: true });
        await table.get('[data-col-head="1"]').trigger("click");
        await table.get('[data-cell="3:0"]').trigger("click");
        expect(table.emitted("select")).toEqual([["row:2"], ["row:2-5"], ["col:f1"], ["cell:3:model"]]);
    });

    it("marks the cited cell in focus mode and selects nothing there", async () => {
        const { table } = mountTable("focus", "cell:3:f1");
        await flushPromises();
        expect(table.get('[data-cell="3:1"]').classes()).toContain("src-cell-cited");
        expect(table.get('[data-cell="3:0"]').classes()).not.toContain("src-cell-cited");
        await table.get('[data-cell="4:0"]').trigger("click");
        expect(table.emitted("select")).toBeUndefined();
    });
});
