<script setup lang="ts">
/**
 * Document outline across files (one root document's order, \input/\include expanded in place):
 * sections, figures and tables of the root the open file belongs to (outline.ts `outlineRoot`).
 * Click (or ↑/↓ and Enter, lib/rowList.ts) jumps to the source; the section under the cursor of
 * the active editor is highlighted. No props: reads the editor context.
 */
import { computed, inject, nextTick, ref, watch } from "vue";
import { useI18n } from "vue-i18n";
import { ChevronRight, Image, Table2 } from "@lucide/vue";

import { EDITOR_CTX } from "@/components/editor/context";
import { useRowListKeys } from "@/lib/rowList";

import { currentOutlineIndex, type OutlineItem } from "./outline";
import { latexProject } from "./project";

const ctx = inject(EDITOR_CTX)!;
const project = latexProject(ctx);
const { t } = useI18n();

const items = computed<OutlineItem[]>(() => {
    void project.entries.value; // dependency: re-flatten when any file's structure changes
    return project.outline(project.openTexFileId.value);
});

const currentIndex = computed(() => {
    const c = project.cursor.value;
    return c ? currentOutlineIndex(items.value, c.fileId, c.pos) : -1;
});

const collapsed = ref(new Set<string>());

/** Items not hidden under a collapsed section, with their index in `items`. */
const visible = computed(() => {
    const out: { item: OutlineItem; index: number; parent: boolean }[] = [];
    let hideDeeperThan = Infinity;
    items.value.forEach((item, index) => {
        if (item.depth <= hideDeeperThan) hideDeeperThan = Infinity;
        if (item.depth > hideDeeperThan) return;
        const parent = items.value[index + 1]?.depth > item.depth;
        out.push({ item, index, parent });
        if (parent && collapsed.value.has(item.id)) hideDeeperThan = item.depth;
    });
    return out;
});

function toggle(id: string): void {
    const next = new Set(collapsed.value);
    if (next.has(id)) next.delete(id);
    else next.add(id);
    collapsed.value = next;
}

function open(item: OutlineItem): void {
    ctx.openPath(item.path, { line: item.line });
}

function title(item: OutlineItem): string {
    if (item.title) return item.title;
    if (item.kind === "section") return t("latex.outline.untitled");
    return item.label ?? t(item.kind === "table" ? "latex.outline.table" : "latex.outline.figure");
}

const list = ref<HTMLElement | null>(null);
useRowListKeys(list);
watch(currentIndex, async (i) => {
    await nextTick();
    list.value?.querySelector<HTMLElement>(`[data-index="${i}"]`)?.scrollIntoView({ block: "nearest" });
});
</script>

<template>
    <div class="flex min-h-0 flex-col text-sm">
        <p v-if="!items.length" class="px-3 py-2 text-xs text-muted-foreground">{{ t("latex.outline.empty") }}</p>
        <ul v-else ref="list" class="min-h-0 overflow-y-auto pb-2" role="tree" :aria-label="t('latex.outline.title')">
            <li
                v-for="{ item, index, parent } in visible"
                :key="item.id"
                role="treeitem"
                :aria-selected="index === currentIndex"
                :aria-expanded="parent ? !collapsed.has(item.id) : undefined"
                :data-index="index"
                data-row
                class="group row-focus flex items-center gap-1 pr-2 hover:bg-accent"
                :class="index === currentIndex ? 'bg-accent font-medium text-foreground' : 'text-muted-foreground'"
                :style="{ paddingLeft: `${0.25 + item.depth * 0.75}rem` }"
            >
                <button
                    v-if="parent"
                    type="button"
                    class="flex size-4 shrink-0 items-center justify-center rounded-sm hover:bg-muted"
                    :aria-label="collapsed.has(item.id) ? t('latex.outline.expand') : t('latex.outline.collapse')"
                    @click="toggle(item.id)"
                >
                    <ChevronRight class="size-3" :class="collapsed.has(item.id) ? '' : 'rotate-90'" />
                </button>
                <span v-else class="size-4 shrink-0" />
                <button
                    type="button"
                    class="flex min-w-0 flex-1 items-center gap-1.5 py-1 text-left"
                    :class="item.kind === 'section' && item.depth === 0 ? 'font-medium text-foreground' : ''"
                    data-row-main
                    @click="open(item)"
                >
                    <Image v-if="item.kind === 'figure'" class="size-3.5 shrink-0" />
                    <Table2 v-else-if="item.kind === 'table'" class="size-3.5 shrink-0" />
                    <span class="truncate" :class="item.kind !== 'section' ? 'text-xs' : ''">{{ title(item) }}</span>
                </button>
            </li>
        </ul>
    </div>
</template>
