<script setup lang="ts">
import { computed, nextTick, ref, watch } from "vue";
import { useI18n } from "vue-i18n";
import { FileWarning } from "@lucide/vue";
import ReviewPill from "@/components/editor/annotations/parts/ReviewPill.vue";
import { markerState } from "@/lib/annotations/review";
import type { VerifyItem } from "@/lib/annotations/types";
import { focusRow, rowsOf, useRowListKeys } from "@/lib/rowList";
import { useRowWindow } from "@/lib/rowWindow";

/**
 * The queue of the Verify mode: one row per claim (review mark, place, sentence) or unsupported
 * statement. Rows have one height (the sentence always takes two lines), so a queue of a thousand
 * claims renders only the rows in view (lib/rowWindow.ts); the current row is scrolled to by its
 * index, and Home/End reach the ends of the whole queue, not of the rendered rows.
 */
const props = defineProps<{ items: VerifyItem[]; currentId: string | null }>();
const emit = defineEmits<{ select: [id: string] }>();
const { t } = useI18n();
const root = ref<HTMLElement | null>(null);
useRowListKeys(root);
const rows = useRowWindow(root, () => props.items.length, { rowHeight: 69, rowSelector: "[data-verify-row]", border: 1 });
const shown = computed(() => props.items.slice(rows.win.value.from, rows.win.value.to));

const place = (i: VerifyItem) => `${i.anchor.path ?? "?"}:${i.context?.line ?? "–"}`;

watch(() => props.currentId, (id) => {
    if (id) rows.reveal(props.items.findIndex((i) => i.id === id));
});

/** Home/End: to the first or last row of the queue (the row keys only know the rendered rows). */
async function onKeydown(e: KeyboardEvent) {
    if ((e.key !== "Home" && e.key !== "End") || e.altKey || e.ctrlKey || e.metaKey || !root.value) return;
    if (!(e.target as HTMLElement).closest("[data-row]")) return;
    e.preventDefault();
    rows.reveal(e.key === "Home" ? 0 : props.items.length - 1);
    await nextTick();
    const list = rowsOf(root.value);
    const row = e.key === "Home" ? list[0] : list[list.length - 1];
    if (row) focusRow(row);
}
</script>

<template>
    <ul ref="root" class="min-h-0 flex-1 divide-y divide-border overflow-auto" data-verify-queue @keydown.capture="onKeydown">
        <!-- The rows above and below the rendered ones (padding would not let a flex child shrink). -->
        <li class="border-0" aria-hidden="true" :style="{ height: `${rows.win.value.before}px` }" data-queue-spacer />
        <li v-for="i in shown" :key="i.id" class="overflow-hidden" :style="{ height: `${rows.rowHeight.value}px` }">
            <button
                type="button"
                class="row-focus block w-full px-3 py-2 text-left hover:bg-accent/50"
                :class="i.id === currentId && 'bg-accent'"
                :data-verify-row="i.id"
                data-row
                :aria-current="i.id === currentId ? 'true' : undefined"
                @click="emit('select', i.id)"
            >
                <span class="flex items-center gap-1.5">
                    <ReviewPill v-if="i.type === 'claim'" :state="markerState(i)" compact />
                    <span v-else class="inline-flex items-center rounded-full bg-accent-amber/15 px-1.5 py-0.5 text-accent-amber">
                        <FileWarning class="size-3" aria-hidden="true" /><span class="sr-only">{{ t("annotations.verify.statement") }}</span>
                    </span>
                    <span class="min-w-0 truncate font-mono text-[11px] text-muted-foreground">{{ place(i) }}</span>
                </span>
                <!-- Always two lines high: every row has the same height (windowing). -->
                <span class="mt-0.5 line-clamp-2 h-8 text-xs">{{ i.anchor.quote }}</span>
            </button>
        </li>
        <li class="border-0" aria-hidden="true" :style="{ height: `${rows.win.value.after}px` }" data-queue-spacer />
    </ul>
</template>
