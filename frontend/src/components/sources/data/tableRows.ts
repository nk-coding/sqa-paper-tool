/**
 * The rows of a CSV/TSV version for the grid, loaded in blocks of {@link BLOCK} as they scroll into
 * view (`GET …/content?offset=&limit=`; versions never change, so a block is fetched once). Very long
 * tables are shown in pages of {@link PAGE_ROWS} rows, so the virtual list stays below the height a
 * browser can lay out.
 */
import { ref, shallowRef, triggerRef, watch } from "vue";
import { errorText } from "@/lib/api";
import type { SourcesApi } from "@/lib/sources/api";
import type { TableWindow } from "@/lib/sources/viewTypes";

export const BLOCK = 200;
export const PAGE_ROWS = 100_000;

export type TableRow = TableWindow["rows"][number];

/** The blocks (0-based block numbers) that rows `from..to` (0-based, `to` exclusive) need. */
export function blocksFor(from: number, to: number, block = BLOCK): number[] {
    if (to <= from) return [];
    const out: number[] = [];
    for (let b = Math.floor(from / block); b <= Math.floor((to - 1) / block); b++) out.push(b);
    return out;
}

/** Text widths (in `ch`) of the columns from the header and the first rows, each 4..32. */
export function columnWidths(header: readonly string[], rows: readonly TableRow[]): number[] {
    return header.map((h, i) => {
        let w = h.length;
        for (const r of rows.slice(0, 60)) w = Math.max(w, (r.cells[i] ?? "").length);
        return Math.min(32, Math.max(4, w)) + 2;
    });
}

export function useTableRows(args: () => { api: SourcesApi; key: string; version: string }) {
    const info = shallowRef<TableWindow | null>(null);
    const error = ref<string | null>(null);
    const blocks = shallowRef(new Map<number, TableRow[]>());
    let pending = new Set<number>();
    let generation = 0;

    async function fetchBlock(b: number, gen: number): Promise<TableWindow> {
        const a = args();
        const content = await a.api.content(a.key, a.version, null, { offset: b * BLOCK, limit: BLOCK });
        const data = content.data;
        if (!data || data.type !== "table") throw new Error("not a table");
        if (gen === generation) {
            blocks.value.set(b, data.rows);
            triggerRef(blocks);
        }
        return data;
    }

    watch(args, async () => {
        const gen = ++generation;
        info.value = null;
        error.value = null;
        blocks.value = new Map();
        pending = new Set([0]);
        try {
            const first = await fetchBlock(0, gen);
            if (gen === generation) info.value = first;
        } catch (err) {
            if (gen === generation) error.value = errorText(err);
        }
    }, { immediate: true, deep: true });

    /** Load the blocks rows `from..to` (0-based, absolute) need. */
    function ensure(from: number, to: number): void {
        const gen = generation;
        for (const b of blocksFor(from, to)) {
            if (blocks.value.has(b) || pending.has(b)) continue;
            pending.add(b);
            fetchBlock(b, gen).catch((err) => {
                if (gen === generation) error.value = errorText(err);
            }).finally(() => pending.delete(b));
        }
    }

    /** Row `index` (0-based, absolute), or null while its block loads. */
    function row(index: number): TableRow | null {
        return blocks.value.get(Math.floor(index / BLOCK))?.[index % BLOCK] ?? null;
    }

    return { info, error, blocks, ensure, row };
}
