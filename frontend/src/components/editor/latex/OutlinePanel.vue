<script setup lang="ts">
/**
 * Document outline across files (one root document's order, \input/\include expanded in place):
 * sections, figures and tables of the root the open file belongs to (outline.ts `outlineRoot`).
 * Click (or ↑/↓ and Enter, lib/rowList.ts) jumps to the source; ←/→ collapse and expand a row as in
 * the file tree; the header collapses or expands all. Collapsed rows are kept per project and root
 * document (outlineFold.ts). The section under the cursor of the active editor is highlighted and
 * revealed. No props: reads the editor context. The header's title folds the whole outline away
 * (`hide`; FilesPanel keeps only the header line at the panel's bottom).
 */
import { computed, inject, nextTick, ref, shallowRef, watch } from "vue";
import { useI18n } from "vue-i18n";
import { ChevronDown, ChevronRight, ChevronsDownUp, ChevronsUpDown, Image, Table2 } from "@lucide/vue";

import { TooltipButton } from "@/components/ui/button";
import { EDITOR_CTX } from "@/components/editor/context";
import { focusRow, useRowListKeys } from "@/lib/rowList";

import { currentOutlineIndex, type OutlineItem } from "./outline";
import { collapseAll, foldKeys, loadFolds, outlineArrow, reveal, saveFolds, visibleRows } from "./outlineFold";
import { latexProject } from "./project";

const emit = defineEmits<{ hide: [] }>();
const ctx = inject(EDITOR_CTX)!;
const project = latexProject(ctx);
const { t } = useI18n();

const rootPath = computed(() => {
    void project.entries.value; // dependency: roots change with any file's structure
    return project.outlineRootPath(project.openTexFileId.value);
});
const items = computed<OutlineItem[]>(() => {
    void project.entries.value; // dependency: re-flatten when any file's structure changes
    return project.outline(rootPath.value);
});
const keys = computed(() => foldKeys(items.value));

const currentIndex = computed(() => {
    const c = project.cursor.value;
    return c ? currentOutlineIndex(items.value, c.fileId, c.pos) : -1;
});

const collapsed = shallowRef<ReadonlySet<string>>(new Set());
watch(rootPath, (root) => (collapsed.value = root ? loadFolds(ctx.projectId, root) : new Set()), { immediate: true });

function setCollapsed(next: ReadonlySet<string>): void {
    if (next === collapsed.value) return;
    collapsed.value = next;
    if (rootPath.value) saveFolds(ctx.projectId, rootPath.value, next);
}

const visible = computed(() => visibleRows(items.value, keys.value, collapsed.value));
const anyParent = computed(() => visible.value.some((r) => r.parent) || collapsed.value.size > 0);

function toggle(key: string): void {
    const next = new Set(collapsed.value);
    if (next.has(key)) next.delete(key);
    else next.add(key);
    setCollapsed(next);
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

/** ←/→ on a focused row (↑/↓, Home/End, Enter stay with useRowListKeys). */
function onKeydown(e: KeyboardEvent): void {
    if (e.defaultPrevented || e.altKey || e.ctrlKey || e.metaKey || e.shiftKey) return;
    const row = (e.target as HTMLElement).closest<HTMLElement>("[data-index]");
    if (!row || (e.target as HTMLElement).closest("[data-row-main]") === null) return;
    const move = outlineArrow(e.key, items.value, keys.value, collapsed.value, Number(row.dataset.index));
    if (!move) return;
    e.preventDefault();
    if (move.kind === "focus") {
        const target = list.value?.querySelector<HTMLElement>(`[data-index="${move.index}"]`);
        if (target) focusRow(target);
    } else if (collapsed.value.has(move.key) !== (move.kind === "collapse")) toggle(move.key);
}

// The cursor moved into another row: open the sections that hide it, then scroll it into view.
watch(() => keys.value[currentIndex.value], (key) => {
    if (key !== undefined) setCollapsed(reveal(items.value, keys.value, collapsed.value, currentIndex.value));
});
watch(currentIndex, async (i) => {
    await nextTick();
    list.value?.querySelector<HTMLElement>(`[data-index="${i}"]`)?.scrollIntoView({ block: "nearest" });
});
</script>

<template>
    <div class="flex min-h-0 flex-1 flex-col text-sm">
        <div class="flex h-8 shrink-0 items-center gap-0.5 bg-panel-header pr-1 pl-1.5">
            <h2 class="min-w-0 flex-1">
                <button type="button" class="flex w-full min-w-0 items-center gap-1 text-left text-xs font-medium" aria-expanded="true" data-outline-hide @click="emit('hide')">
                    <ChevronDown class="size-3.5 shrink-0 text-muted-foreground" />
                    <span class="truncate">{{ t("editor.outline") }}</span>
                </button>
            </h2>
            <template v-if="anyParent">
                <TooltipButton variant="ghost" size="icon-xs" side="bottom" :tooltip="t('latex.outline.collapseAll')" data-outline-collapse-all @click="setCollapsed(collapseAll(items, keys))">
                    <ChevronsDownUp class="size-3.5" />
                </TooltipButton>
                <TooltipButton variant="ghost" size="icon-xs" side="bottom" align="end" :tooltip="t('latex.outline.expandAll')" data-outline-expand-all @click="setCollapsed(new Set())">
                    <ChevronsUpDown class="size-3.5" />
                </TooltipButton>
            </template>
        </div>
        <p v-if="!items.length" class="px-3 py-2 text-xs text-muted-foreground">{{ t("latex.outline.empty") }}</p>
        <ul v-else ref="list" class="min-h-0 flex-1 overflow-y-auto pb-2" role="tree" :aria-label="t('latex.outline.title')" @keydown="onKeydown">
            <li
                v-for="{ item, index, key, parent } in visible"
                :key="item.id"
                role="treeitem"
                :aria-selected="index === currentIndex"
                :aria-expanded="parent ? !collapsed.has(key) : undefined"
                :aria-level="item.depth + 1"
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
                    :aria-label="collapsed.has(key) ? t('latex.outline.expand') : t('latex.outline.collapse')"
                    @click="toggle(key)"
                >
                    <ChevronRight class="size-3" :class="collapsed.has(key) ? '' : 'rotate-90'" />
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
