<script setup lang="ts">
/**
 * A CSV/TSV version as a virtualised grid (ADR 2 §11; lib/rowWindow.ts): a sticky header and row
 * numbers, rows loaded in blocks as they scroll into view. A row number selects the row (Shift: rows
 * from the last one), a header the column, a cell the cell (`row:3-7`, `col:<name>`, `cell:4:<name>`).
 * Keys: arrows, Page, Home/End move the cursor, Enter or Space select there (Shift extends rows), Esc
 * clears. A selection from outside (focus mode, a cited span) scrolls into view.
 */
import { computed, nextTick, ref, watch } from "vue";
import { useI18n } from "vue-i18n";
import { ChevronLeft, ChevronRight } from "@lucide/vue";
import { TooltipButton } from "@/components/ui/button";
import { useRowWindow } from "@/lib/rowWindow";
import type { SourceBrief } from "@/lib/sources/types";
import type { SourceViewerProps } from "../registry";
import RowKeyControl from "./RowKeyControl.vue";
import { cellMarked, colMarked, moveCursor, rowMarked, selectorAt, tableMarks, type GridCursor } from "./tableMarks";
import { columnWidths, PAGE_ROWS, useTableRows } from "./tableRows";

const ROW_H = 24;
const MAX_CELL = 300;
const props = defineProps<SourceViewerProps>();
const emit = defineEmits<{ select: [selector: string]; saved: [source: SourceBrief] }>();
const { t } = useI18n();
const scroller = ref<HTMLElement | null>(null);
const table = useTableRows(() => ({ api: props.api, key: props.source.key, version: props.version }));
const info = table.info;
const header = computed(() => info.value?.header ?? []);
const total = computed(() => info.value?.rows_total ?? 0);
const page = ref(0);
const pages = computed(() => Math.max(1, Math.ceil(total.value / PAGE_ROWS)));
const pageStart = computed(() => page.value * PAGE_ROWS);
const pageCount = computed(() => Math.max(0, Math.min(PAGE_ROWS, total.value - pageStart.value)));
const view = useRowWindow(scroller, () => pageCount.value, { rowHeight: ROW_H, rowSelector: "[data-table-row]" });
const shown = computed(() => {
    const out = [];
    for (let i = view.win.value.from; i < view.win.value.to; i++) out.push({ no: pageStart.value + i + 1, row: table.row(pageStart.value + i) });
    return out;
});
watch([() => view.win.value.from, () => view.win.value.to, pageStart, info], () => table.ensure(pageStart.value + view.win.value.from, pageStart.value + view.win.value.to), { immediate: true });

const widths = computed(() => columnWidths(header.value, table.row(0) ? [...Array(60).keys()].map((i) => table.row(i)).filter((r) => !!r) : []));
const grid = computed(() => ({ gridTemplateColumns: `${String(total.value).length + 3}ch ${widths.value.map((w) => `${w}ch`).join(" ")}` }));
const marks = computed(() => tableMarks(props.selector, header.value));
const oneCell = computed(() => !!marks.value.rows && marks.value.rows.start === marks.value.rows.end && marks.value.col >= 0);
const selectable = computed(() => props.mode !== "focus");
const cursor = ref<GridCursor>({ row: 1, col: -1 });
const focused = ref(false);
let anchor: number | null = null;
let own: string | null = null;

function choose(at: GridCursor, shift = false) {
    cursor.value = at;
    if (!selectable.value) return;
    const sel = selectorAt(at, header.value, shift && at.col < 0 ? anchor : null);
    if (at.row > 0 && at.col < 0 && !shift) anchor = at.row;
    if (!sel) return;
    own = sel;
    emit("select", sel);
}

/** Scroll data row `no` (1-based; its page first) and column `col` into view (`center`: mid-view). */
async function reveal(no: number, col: number, center = false) {
    await nextTick();
    const el = scroller.value;
    if (!el) return;
    if (no > 0) {
        const p = Math.floor((no - 1) / PAGE_ROWS);
        if (p !== page.value) {
            page.value = p;
            await nextTick();
        }
        const top = (no - 1 - pageStart.value) * ROW_H;
        if (center) el.scrollTop = Math.max(0, top + ROW_H - el.clientHeight / 2);
        else if (top < el.scrollTop) el.scrollTop = top;
        else if (top + 2 * ROW_H > el.scrollTop + el.clientHeight) el.scrollTop = top + 2 * ROW_H - el.clientHeight;
    }
    await nextTick();
    if (col >= 0) el.querySelector(`[data-col-head="${col}"]`)?.scrollIntoView({ block: "nearest", inline: "nearest" });
}

watch([() => props.selector, info], () => {
    const m = marks.value;
    if (!info.value || props.selector === own || !m.any) return;
    cursor.value = { row: m.rows?.start ?? 0, col: m.col };
    void reveal(m.rows?.start ?? 0, m.col, true);
}, { immediate: true });

function onKey(e: KeyboardEvent) {
    if (e.ctrlKey || e.metaKey || e.altKey) return;
    const next = moveCursor(cursor.value, e.key, total.value, header.value.length, Math.max(1, Math.floor((scroller.value?.clientHeight ?? 240) / ROW_H) - 1));
    if (next) {
        cursor.value = next;
        void reveal(next.row, next.col);
    } else if ((e.key === "Enter" || e.key === " ") && selectable.value) choose(cursor.value, e.shiftKey);
    else if (e.key === "Escape" && selectable.value && props.selector) {
        own = "";
        emit("select", "");
    } else return;
    e.preventDefault();
}

const at = (row: number, col: number) => focused.value && cursor.value.row === row && cursor.value.col === col;
const cellText = (v: string | undefined) => (v && v.length > MAX_CELL ? `${v.slice(0, MAX_CELL)}…` : v ?? "");
const cursorValue = computed(() => {
    const c = cursor.value;
    if (c.row < 1 || c.col < 0) return null;
    const v = table.row(c.row - 1)?.cells[c.col];
    return v === undefined ? null : { where: `${c.row}:${header.value[c.col] || c.col + 1}`, value: v };
});
function setPage(p: number) {
    page.value = Math.min(pages.value - 1, Math.max(0, p));
    if (scroller.value) scroller.value.scrollTop = 0;
}
</script>

<template>
    <div class="flex h-full min-h-0 flex-col" data-source-viewer="table">
        <div class="flex h-8 shrink-0 items-center gap-1.5 px-2 text-[11px] text-muted-foreground" data-table-toolbar>
            <span class="rounded-full bg-muted px-1.5 py-px font-mono uppercase">{{ info?.format ?? source.format }}</span>
            <span v-if="info" class="truncate tabular-nums">{{ t("sources.data.table.size", { rows: total, cols: header.length }, total) }}</span>
            <template v-if="pages > 1">
                <TooltipButton variant="ghost" size="icon-xs" :disabled="page === 0" :tooltip="t('sources.data.table.prevPage')" data-table-prev @click="setPage(page - 1)"><ChevronLeft /></TooltipButton>
                <span class="tabular-nums" data-table-page>{{ t("sources.data.table.page", { a: pageStart + 1, b: pageStart + pageCount }) }}</span>
                <TooltipButton variant="ghost" size="icon-xs" :disabled="page >= pages - 1" :tooltip="t('sources.data.table.nextPage')" data-table-next @click="setPage(page + 1)"><ChevronRight /></TooltipButton>
            </template>
            <span class="ml-auto flex min-w-0 items-center">
                <RowKeyControl v-if="info && mode === 'view'" :api="api" :source="source" :header="header" :editable="editable" @saved="(s) => emit('saved', s)" />
            </span>
        </div>
        <p v-if="table.error.value" class="p-3 text-xs text-destructive">{{ table.error.value }}</p>
        <p v-else-if="!info" class="p-3 text-xs text-muted-foreground">{{ t("shell.common.loading") }}</p>
        <div
            v-else
            ref="scroller"
            class="relative min-h-0 flex-1 overflow-auto border-t border-border font-mono text-[11px] outline-none focus-visible:ring-1 focus-visible:ring-ring focus-visible:ring-inset"
            tabindex="0"
            role="grid"
            :aria-label="t('sources.data.table.label', { name: source.name })"
            :aria-rowcount="total + 1"
            :aria-colcount="header.length + 1"
            data-table-grid
            @keydown="onKey"
            @focus="focused = true"
            @blur="focused = false"
        >
            <div class="min-w-max">
                <div class="sticky top-0 z-(--z-sticky) grid h-6 bg-panel-header font-sans font-medium" :style="grid" role="row">
                    <span class="sticky left-0 z-10 bg-panel-header" role="columnheader" />
                    <span
                        v-for="(h, c) in header"
                        :key="c"
                        class="cursor-pointer truncate border-l border-border px-1.5 leading-6 hover:bg-accent"
                        :class="[colMarked(marks, c) && 'src-cell-cited text-accent-blue-ink', at(0, c) && 'src-cell-target']"
                        role="columnheader"
                        :aria-selected="colMarked(marks, c)"
                        :data-col-head="c"
                        @click="choose({ row: 0, col: c })"
                    >{{ h || `#${c + 1}` }}</span>
                </div>
                <div aria-hidden="true" :style="{ height: `${view.win.value.before}px` }" />
                <div v-for="r in shown" :key="r.no" class="grid h-6 border-t border-border/60" :style="grid" role="row" :aria-rowindex="r.no + 1" data-table-row :data-row-no="r.no">
                    <span
                        class="sticky left-0 cursor-pointer bg-background pr-1.5 text-right leading-6 text-muted-foreground tabular-nums hover:bg-accent"
                        :class="[rowMarked(marks, r.no) && 'src-cell-cited text-accent-blue-ink', at(r.no, -1) && 'src-cell-target']"
                        role="rowheader"
                        :aria-selected="rowMarked(marks, r.no)"
                        data-row-head
                        @click="(e: MouseEvent) => choose({ row: r.no, col: -1 }, e.shiftKey)"
                    >{{ r.no }}</span>
                    <template v-if="r.row">
                        <span
                            v-for="(_, c) in header"
                            :key="c"
                            class="cursor-pointer truncate border-l border-border/60 px-1.5 leading-6 hover:bg-accent/60"
                            :class="[cellMarked(marks, r.no, c) && (oneCell ? 'src-cell-cited src-cell-target' : 'src-cell-cited'), at(r.no, c) && 'src-cell-target']"
                            role="gridcell"
                            :aria-selected="cellMarked(marks, r.no, c)"
                            :data-cell="`${r.no}:${c}`"
                            @click="choose({ row: r.no, col: c })"
                        >{{ cellText(r.row.cells[c]) }}</span>
                    </template>
                    <span v-else class="px-1.5 leading-6 text-muted-foreground" role="gridcell">…</span>
                </div>
                <div aria-hidden="true" :style="{ height: `${view.win.value.after}px` }" />
            </div>
        </div>
        <p v-if="info && mode !== 'pick'" class="flex h-7 shrink-0 items-center gap-2 border-t border-border px-2 text-[11px]" data-table-cell-value>
            <template v-if="cursorValue">
                <span class="shrink-0 font-mono text-muted-foreground">{{ cursorValue.where }}</span>
                <span class="truncate font-mono">{{ cursorValue.value }}</span>
            </template>
            <span v-else class="truncate text-muted-foreground">{{ selectable ? t("sources.data.table.hint") : t("sources.data.table.cellHint") }}</span>
        </p>
    </div>
</template>
