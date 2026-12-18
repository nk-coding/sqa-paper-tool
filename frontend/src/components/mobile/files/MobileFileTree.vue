<script setup lang="ts">
/**
 * The project's files on a phone as the tree the desktop shows (lib/writing/tree.ts, drawn row by row as
 * in `visibleRows`): folders first, then files, each by name, a level's rows indented under their
 * folder. A tap on a folder folds or unfolds it (all start open); a tap on a file opens it (`?path=`).
 * Read-only: no menus, no drag. A folder row is a disclosure button (`aria-expanded`); the rows are one
 * tab stop, arrows move (useRowListKeys).
 */
import { computed, ref } from "vue";
import { RouterLink } from "vue-router";
import { ChevronDown, ChevronRight, File, FileImage, FileText, Folder } from "@lucide/vue";
import { visibleRows } from "@/components/editor/tree/treeContext";
import { useRowListKeys } from "@/lib/rowList";
import { buildTree, isLatexFile, previewKind, type TreeNode } from "@/lib/writing/tree";
import type { EditorFile } from "@/lib/writing/types";

const props = defineProps<{ files: EditorFile[] }>();
/** The folded folders, kept while a file is open (the screen stays mounted). */
const collapsed = defineModel<ReadonlySet<string>>("collapsed", { required: true });

const rows = computed(() =>
    visibleRows(buildTree(props.files), collapsed.value).flatMap((r) => (r.kind === "node" ? [{ node: r.node, depth: r.depth }] : [])));
const list = ref<HTMLElement | null>(null);
useRowListKeys(list);

function toggle(path: string) {
    const next = new Set(collapsed.value);
    if (!next.delete(path)) next.add(path);
    collapsed.value = next;
}
function icon(node: TreeNode) {
    const f = node.file;
    if (!f) return File;
    if (previewKind(f) !== "none") return FileImage;
    return isLatexFile(f.path) || f.kind === "text" ? FileText : File;
}
const indent = (depth: number) => ({ paddingLeft: `${0.75 + depth * 1.25}rem` });
const ROW = "flex min-h-11 w-full items-center gap-2 py-1.5 pr-4 text-left text-sm";
</script>

<template>
    <ul ref="list" class="min-h-0 flex-1 divide-y divide-border overflow-y-auto" data-mobile-files>
        <li v-for="r in rows" :key="r.node.path" class="row-focus" data-row>
            <button
                v-if="r.node.isFolder"
                type="button"
                :class="ROW"
                :style="indent(r.depth)"
                :aria-expanded="!collapsed.has(r.node.path)"
                data-row-main
                :data-file-row="r.node.path"
                :data-depth="r.depth"
                @click="toggle(r.node.path)"
            >
                <component :is="collapsed.has(r.node.path) ? ChevronRight : ChevronDown" class="size-4 shrink-0 text-muted-foreground" aria-hidden="true" />
                <Folder class="size-4 shrink-0 text-muted-foreground" aria-hidden="true" />
                <span class="min-w-0 flex-1 truncate">{{ r.node.name }}</span>
            </button>
            <RouterLink
                v-else
                :to="{ query: { path: r.node.path } }"
                :class="ROW"
                :style="indent(r.depth)"
                data-row-main
                :data-file-row="r.node.path"
                :data-depth="r.depth"
            >
                <span class="size-4 shrink-0" aria-hidden="true" />
                <component :is="icon(r.node)" class="size-4 shrink-0 text-muted-foreground" aria-hidden="true" />
                <span class="min-w-0 flex-1 truncate">{{ r.node.name }}</span>
            </RouterLink>
        </li>
    </ul>
</template>
