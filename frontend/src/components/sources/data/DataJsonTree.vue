<script setup lang="ts">
/**
 * A JSON version as a lazily expanding tree (ADR 2 §11): a node's children load when it opens, more on
 * request; choosing a node selects its RFC 6901 pointer (`key:/rq1/precision`). Beside the tree (not in
 * the compact picker) the chosen node pretty-printed. Keys: ↑/↓ move, → opens, ← closes or goes to the
 * parent, Enter selects, Esc clears. A selection from outside opens the way to it.
 */
import { computed, nextTick, ref, watch } from "vue";
import { useI18n } from "vue-i18n";
import { ChevronRight } from "@lucide/vue";
import { errorText } from "@/lib/api";
import { useRowListKeys, focusRow } from "@/lib/rowList";
import { parsePointer, pointerSelector } from "@/lib/sources/viewSelectors";
import type { JsonChild } from "@/lib/sources/viewTypes";
import MonacoText from "../MonacoText.vue";
import type { SourceViewerProps } from "../registry";
import { useJsonTree, type JsonRow } from "./jsonTree";

const props = defineProps<SourceViewerProps>();
const emit = defineEmits<{ select: [selector: string] }>();
const { t } = useI18n();
const list = ref<HTMLElement | null>(null);
useRowListKeys(list);
const tree = useJsonTree(() => ({ api: props.api, key: props.source.key, version: props.version }));
const selected = computed(() => parsePointer(props.selector));
const selectable = computed(() => props.mode !== "focus");
const detail = ref<{ text: string; cut: boolean } | null>(null);
const detailError = ref<string | null>(null);
let own: string | null = null;

watch([() => props.selector, () => props.version], async ([sel], _old, onCleanup) => {
    let stale = false;
    onCleanup(() => (stale = true));
    detailError.value = null;
    if (props.mode === "pick") return;
    try {
        const c = await props.api.content(props.source.key, props.version, sel || null, { limit: 1 });
        if (!stale) detail.value = { text: c.text, cut: c.data?.type === "json" && c.data.text_truncated };
    } catch (err) {
        if (!stale) detailError.value = errorText(err);
    }
}, { immediate: true });

watch([selected, tree.root], async ([pointer, root]) => {
    if (!root || !pointer || props.selector === own) return;
    await tree.expandTo(pointer);
    await nextTick();
    list.value?.querySelector(`[data-json-pointer="${CSS.escape(pointer)}"]`)?.scrollIntoView({ block: "center" });
}, { immediate: true });

function choose(child: JsonChild) {
    if (!selectable.value) return;
    own = pointerSelector(child.pointer);
    emit("select", own);
}

function onKey(e: KeyboardEvent, row: JsonRow) {
    if (row.kind !== "node") return;
    const c = row.child;
    if (e.key === "ArrowRight" && c.size && !row.open) tree.toggle(c.pointer, true);
    else if (e.key === "ArrowLeft" && row.open) tree.toggle(c.pointer, false);
    else if (e.key === "ArrowLeft") {
        const parent = c.pointer.slice(0, c.pointer.lastIndexOf("/"));
        const el = list.value?.querySelector<HTMLElement>(`[data-json-pointer="${CSS.escape(parent)}"]`);
        if (el) focusRow(el);
    } else if (e.key === "Escape" && selectable.value && props.selector) {
        own = "";
        emit("select", "");
    } else return;
    e.preventDefault();
}

const summary = (c: JsonChild) => (c.type === "array" ? `[${c.size}]` : c.type === "object" ? `{${c.size}}` : c.preview ?? "");
const TONES: Record<string, string> = { string: "text-accent-blue-ink", number: "text-accent-amber", boolean: "text-accent-amber", null: "text-muted-foreground" };
const rowKey = (r: JsonRow) => (r.kind === "node" ? r.child.pointer : `more:${r.parent}`);
</script>

<template>
    <div class="flex h-full min-h-0 flex-col" data-source-viewer="json">
        <div class="flex h-8 shrink-0 items-center gap-1.5 px-2 text-[11px] text-muted-foreground">
            <span class="rounded-full bg-muted px-1.5 py-px font-mono uppercase">json</span>
            <span v-if="tree.root.value" class="truncate">{{ t(`sources.data.json.type.${tree.root.value.value_type}`) }} · {{ t("sources.data.json.children", { n: tree.root.value.children_total }, tree.root.value.children_total) }}</span>
        </div>
        <p v-if="tree.error.value" class="p-3 text-xs text-destructive">{{ tree.error.value }}</p>
        <p v-else-if="!tree.root.value" class="p-3 text-xs text-muted-foreground">{{ t("shell.common.loading") }}</p>
        <div v-else class="flex min-h-0 flex-1 border-t border-border">
            <ul ref="list" class="min-h-0 min-w-0 flex-1 overflow-auto py-0.5 font-mono text-[11px]" role="tree" :aria-label="t('sources.data.json.label', { name: source.name })" data-json-tree>
                <li v-for="r in tree.rows.value" :key="rowKey(r)" role="none">
                    <button
                        v-if="r.kind === 'node'"
                        type="button"
                        class="row-focus flex h-6 w-full items-center gap-1 pr-2 text-left hover:bg-accent/60"
                        :class="selected === r.child.pointer && 'src-cell-cited'"
                        :style="{ paddingLeft: `${r.depth * 14 + 4}px` }"
                        role="treeitem"
                        :aria-expanded="r.child.size ? r.open : undefined"
                        :aria-selected="selected === r.child.pointer"
                        data-row
                        :data-json-pointer="r.child.pointer"
                        @click="choose(r.child)"
                        @dblclick="r.child.size && tree.toggle(r.child.pointer)"
                        @keydown="(e: KeyboardEvent) => onKey(e, r)"
                    >
                        <span
                            class="flex size-4 shrink-0 items-center justify-center rounded hover:bg-accent"
                            :class="!r.child.size && 'invisible'"
                            data-json-toggle
                            @click.stop="tree.toggle(r.child.pointer)"
                        ><ChevronRight class="size-3 transition-transform" :class="r.open && 'rotate-90'" aria-hidden="true" /></span>
                        <span class="shrink-0" :class="typeof r.child.key === 'number' ? 'text-muted-foreground' : 'font-medium'">{{ r.child.key }}</span>
                        <span class="shrink-0 text-muted-foreground">:</span>
                        <span class="min-w-0 truncate" :class="TONES[r.child.type] ?? 'text-muted-foreground'">{{ summary(r.child) }}</span>
                    </button>
                    <button
                        v-else
                        type="button"
                        class="row-focus flex h-6 w-full items-center text-left text-muted-foreground hover:bg-accent/60 hover:text-foreground"
                        :style="{ paddingLeft: `${r.depth * 14 + 24}px` }"
                        data-row
                        data-json-more
                        @click="tree.load(r.parent)"
                    >{{ t("sources.data.json.more", { n: r.left }, r.left) }}</button>
                </li>
            </ul>
            <div v-if="mode !== 'pick'" class="flex min-h-0 w-[45%] shrink-0 flex-col border-l border-border" data-json-detail>
                <p class="flex h-7 shrink-0 items-center gap-1.5 bg-panel-header px-2 text-[11px] text-muted-foreground">
                    <span class="truncate font-mono">{{ selected ? selected : t("sources.data.json.whole") }}</span>
                    <span v-if="detail?.cut" class="ml-auto shrink-0 rounded-full bg-muted px-1.5">{{ t("sources.data.json.cut") }}</span>
                </p>
                <p v-if="detailError" class="p-2 text-xs text-destructive">{{ detailError }}</p>
                <div v-else-if="detail" class="min-h-0 flex-1"><MonacoText :text="detail.text" format="json" read-only :label="source.name" /></div>
            </div>
        </div>
    </div>
</template>
