<script setup lang="ts">
/**
 * Two versions of a CSV/TSV source as a row diff (ADR 2 §11): one grid with the old and the new row
 * number, added rows green, removed rows red, changed rows with their changed cells (old → new) amber,
 * long runs of equal rows folded. The evidence's previous rows are marked on the old numbers (amber),
 * its current rows on the new ones (blue). Up to {@link DIFF_ROWS} rows of each version are compared.
 */
import { computed, ref, watch } from "vue";
import { useI18n } from "vue-i18n";
import { errorText } from "@/lib/api";
import type { SourcesApi } from "@/lib/sources/api";
import type { TableWindow } from "@/lib/sources/viewTypes";
import { useRowWindow } from "@/lib/rowWindow";
import type { SourceDiffProps } from "../registry";
import { diffRows, type DiffRow } from "./rowDiff";
import { cellMarked, rowTouched, tableMarks } from "./tableMarks";
import { columnWidths, type TableRow } from "./tableRows";

const DIFF_ROWS = 20_000;
const PAGE = 5000;
const props = defineProps<SourceDiffProps>();
const { t } = useI18n();
const scroller = ref<HTMLElement | null>(null);
type Side = { header: string[]; rows: TableRow[]; total: number };
const sides = ref<{ a: Side; b: Side } | null>(null);
const error = ref<string | null>(null);

async function loadSide(api: SourcesApi, key: string, version: string): Promise<Side> {
    const rows: TableRow[] = [];
    let data: TableWindow | null = null;
    do {
        const c = await api.content(key, version, null, { offset: rows.length, limit: PAGE });
        if (c.data?.type !== "table") throw new Error("not a table");
        data = c.data;
        rows.push(...data.rows);
    } while (data.more && rows.length < DIFF_ROWS);
    return { header: data.header, rows, total: data.rows_total };
}

watch(() => [props.source.key, props.from, props.to] as const, async ([key, from, to], _old, onCleanup) => {
    let stale = false;
    onCleanup(() => (stale = true));
    sides.value = null;
    error.value = null;
    try {
        const [a, b] = await Promise.all([loadSide(props.api, key, from), loadSide(props.api, key, to)]);
        if (!stale) sides.value = { a, b };
    } catch (err) {
        if (!stale) error.value = errorText(err);
    }
}, { immediate: true });

const rows = computed<DiffRow[]>(() => (sides.value ? diffRows(sides.value.a.rows, sides.value.b.rows, sides.value.a.header, sides.value.b.header) : []));
const header = computed(() => sides.value?.b.header ?? []);
const counts = computed(() => {
    const n = { added: 0, removed: 0, changed: 0 };
    for (const r of rows.value) if (r.op !== "same" && r.op !== "skip") n[r.op]++;
    return n;
});
const columns = computed(() => {
    const s = sides.value;
    if (!s) return { added: [], removed: [] };
    return { added: s.b.header.filter((h) => !s.a.header.includes(h)), removed: s.a.header.filter((h) => !s.b.header.includes(h)) };
});
const cut = computed(() => !!sides.value && (sides.value.a.total > sides.value.a.rows.length || sides.value.b.total > sides.value.b.rows.length));
const digits = computed(() => String(Math.max(sides.value?.a.total ?? 0, sides.value?.b.total ?? 0)).length + 2);
/** Column widths from the first rows and every row that differs, a changed cell as `old → new`. */
const widths = computed(() => {
    const sample = rows.value.filter((r, i) => r.op !== "skip" && (i < 60 || r.op !== "same")).slice(0, 400);
    return columnWidths(header.value, sample.map((r) => ({ no: 0, cells: cellsOf(r).map((v, j) => (oldCell(r, j) !== null ? `${oldCell(r, j)} → ${v}` : v)) })));
});
const grid = computed(() => ({ gridTemplateColumns: `${digits.value}ch ${digits.value}ch ${widths.value.map((w) => `${w}ch`).join(" ")}` }));
const before = computed(() => tableMarks(props.fromSelector ?? "", sides.value?.a.header ?? []));
const after = computed(() => tableMarks(props.toSelector ?? "", header.value));
const view = useRowWindow(scroller, () => rows.value.length, { rowHeight: 24, rowSelector: "[data-diff-row]" });
const shown = computed(() => rows.value.slice(view.win.value.from, view.win.value.to).map((r, i) => ({ r, at: view.win.value.from + i })));

/** The cells a row shows under the new header (a removed row's cells by column name). */
function cellsOf(r: DiffRow): string[] {
    if (r.op === "skip") return [];
    if (r.op !== "removed") return r.b.cells;
    const ha = sides.value!.a.header;
    return header.value.map((name) => r.a.cells[ha.indexOf(name)] ?? "");
}
function oldCell(r: DiffRow, j: number): string | null {
    if (r.op !== "changed" || !r.changed.includes(j)) return null;
    const i = sides.value!.a.header.indexOf(header.value[j]);
    return i < 0 ? "" : r.a.cells[i] ?? "";
}
const tone = (r: DiffRow) => (r.op === "added" ? "src-row-added" : r.op === "removed" ? "src-row-removed text-muted-foreground" : "");
</script>

<template>
    <div class="flex h-full min-h-0 flex-col" data-source-diff="table">
        <p v-if="error" class="p-3 text-xs text-destructive">{{ error }}</p>
        <p v-else-if="!sides" class="p-3 text-xs text-muted-foreground">{{ t("shell.common.loading") }}</p>
        <template v-else>
            <p class="flex h-8 shrink-0 items-center gap-2 px-2 text-[11px] text-muted-foreground" data-diff-summary>
                <span class="rounded-full bg-muted px-1.5 py-px tabular-nums">+{{ counts.added }}</span>
                <span class="rounded-full bg-muted px-1.5 py-px tabular-nums">−{{ counts.removed }}</span>
                <span class="rounded-full bg-accent-amber/15 px-1.5 py-px text-accent-amber tabular-nums">~{{ counts.changed }}</span>
                <span v-if="columns.added.length" class="truncate">{{ t("sources.data.diff.colsAdded", { cols: columns.added.join(", ") }) }}</span>
                <span v-if="columns.removed.length" class="truncate">{{ t("sources.data.diff.colsRemoved", { cols: columns.removed.join(", ") }) }}</span>
                <span v-if="cut" class="ml-auto shrink-0">{{ t("sources.data.diff.cut", { n: DIFF_ROWS }) }}</span>
            </p>
            <div ref="scroller" class="relative min-h-0 flex-1 overflow-auto border-t border-border font-mono text-[11px]" role="grid" :aria-label="t('sources.data.diff.label')">
                <div class="min-w-max">
                    <div class="sticky top-0 z-(--z-sticky) grid h-6 bg-panel-header font-sans font-medium" :style="grid" role="row">
                        <span class="pr-1.5 text-right leading-6 text-muted-foreground" role="columnheader">{{ t("sources.data.diff.old") }}</span>
                        <span class="pr-1.5 text-right leading-6 text-muted-foreground" role="columnheader">{{ t("sources.data.diff.new") }}</span>
                        <span v-for="(h, c) in header" :key="c" class="truncate border-l border-border px-1.5 leading-6" role="columnheader">{{ h || `#${c + 1}` }}</span>
                    </div>
                    <div aria-hidden="true" :style="{ height: `${view.win.value.before}px` }" />
                    <template v-for="{ r, at } in shown" :key="at">
                        <div v-if="r.op === 'skip'" class="grid h-6 border-t border-border/60 bg-muted/40" :style="grid" data-diff-row="skip">
                            <span class="col-span-full px-2 leading-6 text-muted-foreground italic">{{ t("sources.data.diff.same", { n: r.n }, r.n) }}</span>
                        </div>
                        <div v-else class="grid h-6 border-t border-border/60" :class="tone(r)" :style="grid" role="row" :data-diff-row="r.op">
                            <span class="pr-1.5 text-right leading-6 text-muted-foreground tabular-nums" :class="r.op !== 'added' && rowTouched(before, r.a.no) && 'src-row-prev'">{{ r.op !== "added" ? r.a.no : "" }}</span>
                            <span class="pr-1.5 text-right leading-6 text-muted-foreground tabular-nums" :class="r.op !== 'removed' && rowTouched(after, r.b.no) && 'src-cell-cited text-accent-blue-ink'">{{ r.op !== "removed" ? r.b.no : "" }}</span>
                            <span
                                v-for="(v, j) in cellsOf(r)"
                                :key="j"
                                class="truncate border-l border-border/60 px-1.5 leading-6"
                                :class="[oldCell(r, j) !== null && 'src-cell-changed', r.op !== 'removed' && cellMarked(after, r.b.no, j) && 'src-cell-target']"
                            ><template v-if="oldCell(r, j) !== null"><s class="text-muted-foreground">{{ oldCell(r, j) }}</s> → </template>{{ v }}</span>
                        </div>
                    </template>
                    <div aria-hidden="true" :style="{ height: `${view.win.value.after}px` }" />
                </div>
            </div>
        </template>
    </div>
</template>
