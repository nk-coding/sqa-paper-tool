<script setup lang="ts">
import { computed, nextTick, ref, watch } from "vue";
import { useI18n } from "vue-i18n";
import { FileWarning } from "@lucide/vue";
import ReviewPill from "@/components/editor/annotations/parts/ReviewPill.vue";
import GroupHeaderRow from "@/components/verify/groups/GroupHeaderRow.vue";
import GroupPill from "@/components/verify/groups/GroupPill.vue";
import type { QueueRow } from "@/lib/annotations/groups";
import { markerState, queuePlace } from "@/lib/annotations/review";
import type { GroupProgress, ReportFormat, ValidationGroup, VerifyItem } from "@/lib/annotations/types";
import { focusRow, rowsOf, useRowListKeys } from "@/lib/rowList";
import { useRowWindow } from "@/lib/rowWindow";

/**
 * The queue of the Verify mode: one row per claim (review mark, place, group, sentence) or unsupported
 * statement; with `rows` ("group by group") also a header row per validation group, as high as an
 * item row. Rows have one height (the sentence always takes two lines), so a queue of a thousand
 * claims renders only the rows in view (lib/rowWindow.ts); the current row is scrolled to by its
 * index, and Home/End reach the ends of the whole queue, not of the rendered rows. Ctrl/⌘-click
 * adds a claim to the selection, Shift-click a range (moving several claims to a group at once).
 */
const props = defineProps<{
    items: VerifyItem[];
    currentId: string | null;
    /** The item whose mark the pointer is on in the Document view (ADR 9): its row is highlighted. */
    hoveredId?: string | null;
    rows?: QueueRow[] | null;
    selected?: ReadonlySet<string>;
    groupName?: (id: string | null | undefined) => string | null;
    ungrouped?: GroupProgress | null;
    canExport?: boolean;
    canSignOff?: boolean;
}>();
const emit = defineEmits<{
    select: [id: string, mode: "one" | "toggle" | "range"];
    toggleGroup: [headerId: string];
    signoff: [group: ValidationGroup];
    export: [format: ReportFormat, group: ValidationGroup | null];
}>();
const { t } = useI18n();
const root = ref<HTMLElement | null>(null);
useRowListKeys(root);
const list = computed<QueueRow[]>(() => props.rows ?? props.items.map((item) => ({ kind: "item", id: item.id, item })));
const view = useRowWindow(root, () => list.value.length, { rowHeight: 69, rowSelector: "[data-verify-row]", border: 1 });
const shown = computed(() => list.value.slice(view.win.value.from, view.win.value.to));

const place = (i: VerifyItem) => queuePlace(i, t);
const groupOfItem = (i: VerifyItem) => (i.type === "claim" && i.group_id && props.groupName ? props.groupName(i.group_id) : null);
const mode = (e: MouseEvent) => (e.shiftKey ? "range" : e.ctrlKey || e.metaKey ? "toggle" : "one");

const revealCurrent = () => props.currentId && view.reveal(list.value.findIndex((r) => r.id === props.currentId));
watch(() => props.currentId, revealCurrent);

/** Back/forward (useVerifyHistory): the scroll to keep, and putting it back (null: the current row in view). */
defineExpose({
    scrollTop: () => root.value?.scrollTop ?? 0,
    restore(top: number | null) {
        const el = root.value;
        if (!el || top === null) return void revealCurrent();
        el.scrollTop = top;
        view.follow();
        revealCurrent(); // the current row stays in view, as it was when the place was left
    },
});

/** Home/End: to the first or last row of the queue (the row keys only know the rendered rows). */
async function onKeydown(e: KeyboardEvent) {
    if ((e.key !== "Home" && e.key !== "End") || e.altKey || e.ctrlKey || e.metaKey || !root.value) return;
    if (!(e.target as HTMLElement).closest("[data-row]")) return;
    e.preventDefault();
    view.reveal(e.key === "Home" ? 0 : list.value.length - 1);
    await nextTick();
    const all = rowsOf(root.value);
    const row = e.key === "Home" ? all[0] : all[all.length - 1];
    if (row) focusRow(row);
}
</script>

<template>
    <ul ref="root" class="min-h-0 flex-1 divide-y divide-border overflow-auto" data-verify-queue @keydown.capture="onKeydown">
        <!-- The rows above and below the rendered ones (padding would not let a flex child shrink). -->
        <li class="border-0" aria-hidden="true" :style="{ height: `${view.win.value.before}px` }" data-queue-spacer />
        <li v-for="r in shown" :key="r.id" class="overflow-hidden" :style="{ height: `${view.rowHeight.value}px` }">
            <GroupHeaderRow
                v-if="r.kind === 'group'"
                :group="r.group"
                :ungrouped="ungrouped ?? null"
                :count="r.count"
                :collapsed="r.collapsed"
                :can-export="!!canExport"
                :can-sign-off="!!canSignOff"
                @toggle="emit('toggleGroup', r.id)"
                @signoff="r.group && emit('signoff', r.group)"
                @export="(f) => emit('export', f, r.group)"
            />
            <button
                v-else
                type="button"
                class="row-focus block w-full px-3 py-2 text-left hover:bg-accent/50"
                :class="[r.id === currentId && 'bg-accent', selected?.has(r.id) && r.id !== currentId && 'bg-accent-blue/10', r.id === hoveredId && r.id !== currentId && 'bg-accent/50']"
                :data-verify-row="r.id"
                :data-selected="selected?.has(r.id) || undefined"
                data-row
                :aria-current="r.id === currentId ? 'true' : undefined"
                @click="(e: MouseEvent) => emit('select', r.id, mode(e))"
            >
                <span class="flex items-center gap-1.5">
                    <ReviewPill v-if="r.item.type === 'claim'" :state="markerState(r.item)" compact />
                    <span v-else class="inline-flex items-center rounded-full bg-accent-amber/15 px-1.5 py-0.5 text-accent-amber">
                        <FileWarning class="size-3" aria-hidden="true" /><span class="sr-only">{{ t("annotations.verify.statement") }}</span>
                    </span>
                    <span class="min-w-0 truncate font-mono text-[11px] text-muted-foreground">{{ place(r.item) }}</span>
                    <GroupPill v-if="!props.rows && groupOfItem(r.item)" class="ml-auto" :name="groupOfItem(r.item)" />
                </span>
                <!-- Always two lines high: every row has the same height (windowing). -->
                <span class="mt-0.5 line-clamp-2 h-8 text-xs">{{ r.item.anchor.quote }}</span>
            </button>
        </li>
        <li class="border-0" aria-hidden="true" :style="{ height: `${view.win.value.after}px` }" data-queue-spacer />
    </ul>
</template>
