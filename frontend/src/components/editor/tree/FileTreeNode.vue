<script setup lang="ts">
/**
 * One row of the file tree (ported from mpa-corpus `ProjectTreeNode`). Its children are not in
 * here: the tree draws a flat list of rows, and the guide lines beside them belong to that list
 * (`FileTree.vue`). Everything about the TREE (keyboard, open folders, the drag, the row being
 * renamed) arrives by injection; this renders one row and reports what was done to it.
 *
 * The row is ONE element: focus target, drag source, drop target and context-menu trigger,
 * because to a person they are the same thing. One column at the left: the chevron of a folder
 * (out of the tab order; a tree is one tab stop) or the icon of a file.
 */
import { computed, inject, onBeforeUnmount } from "vue";
import { useI18n } from "vue-i18n";
import { ChevronDown, ChevronRight, Eye, File, FileImage, FileText, Lock, Shapes, Star, Workflow } from "@lucide/vue";
import { ContextMenu, ContextMenuContent, ContextMenuTrigger } from "@/components/ui/context-menu";
import { TooltipHint } from "@/components/ui/tooltip";
import { isDrawioPath } from "@/lib/diagrams/drawio";
import { isHylimoPath } from "@/lib/hylimo/diagrams";
import { isLatexFile, previewKind, type TreeNode } from "@/lib/writing/tree";
import TreeMenuItems from "./TreeMenuItems.vue";
import TreeNameInput from "./TreeNameInput.vue";
import { dropDirOf, fileTreeKey, inDropTarget, treeIndent } from "./treeContext";

const props = defineProps<{ node: TreeNode; depth: number }>();
const { t } = useI18n();
const tree = inject(fileTreeKey)!;
/** This row's context menu: the only tree menu open while it is, its row takes the tab stop. */
function menu(o: boolean) {
    tree.setMenu(props.node.path, o);
    if (o) tree.focusPath.value = props.node.path;
}

const open = computed(() => tree.isOpen(props.node));
const active = computed(() => props.node.path === tree.activePath.value);
const renaming = computed(() => tree.renamingPath.value === props.node.path);
const draggable = computed(() => tree.mutable(props.node) && !renaming.value);
const isMain = computed(() => !!props.node.file && props.node.path === tree.mainPath.value);
/** The PDF on screen is this document's (it follows the PDF, not the open file). */
const inPdf = computed(() => !!props.node.file && props.node.path === tree.pdfPath.value);
const icon = computed(() => {
    const f = props.node.file;
    if (!f) return File;
    if (previewKind(f) !== "none") return FileImage;
    if (isHylimoPath(f.path)) return Shapes;
    if (isDrawioPath(f.path)) return Workflow;
    return isLatexFile(f.path) || f.kind === "text" ? FileText : File;
});

function onDragStart(event: DragEvent): void {
    if (!draggable.value) return event.preventDefault();
    tree.dragging.value = props.node;
    // Something has to be in the payload or Firefox starts no drag; the path is what a drop
    // anywhere else would mean.
    event.dataTransfer?.setData("text/plain", props.node.path);
    if (event.dataTransfer) event.dataTransfer.effectAllowed = "move";
}

function onDragEnd(): void {
    tree.dragging.value = null;
    tree.dropDir.value = null;
}

/** A row answers for the folder it stands for (a file: the folder it is in) and stops there,
 *  so a refused drop (a folder into itself) never falls through to the root. */
function onDragOver(event: DragEvent): void {
    event.stopPropagation();
    tree.dragOver(event, dropDirOf(props.node));
}

function onDrop(event: DragEvent): void {
    event.stopPropagation();
    tree.drop(event, dropDirOf(props.node));
}

/** A closed folder held over for a moment opens itself, so a drop three levels down needs no
 *  second trip. */
let spring: ReturnType<typeof setTimeout> | undefined;
function onDragEnter(): void {
    if (!props.node.isFolder || open.value) return;
    clearTimeout(spring);
    spring = setTimeout(() => {
        if (tree.dropDir.value === props.node.path) tree.setOpen(props.node, true);
    }, 700);
}
onBeforeUnmount(() => clearTimeout(spring));
</script>

<template>
    <ContextMenu :open="tree.openMenu.value === node.path" @update:open="menu">
        <ContextMenuTrigger as-child>
            <div
                role="treeitem"
                data-tree="row"
                :data-path="node.path"
                :aria-level="depth + 1"
                :aria-selected="active"
                :aria-expanded="node.isFolder ? open : undefined"
                :tabindex="node.path === tree.focusPath.value ? 0 : -1"
                :draggable="draggable"
                class="relative flex h-7 cursor-pointer items-center gap-1.5 rounded-md pr-2 text-xs outline-none select-none row-focus data-[state=open]:ring-1 data-[state=open]:ring-ring data-[state=open]:ring-inset"
                :class="[
                    active ? 'bg-accent font-medium text-accent-foreground' : inDropTarget(node.path, tree.dropDir.value) ? 'bg-accent/50' : 'hover:bg-muted/60',
                    tree.dragging.value?.path === node.path ? 'opacity-50' : '',
                ]"
                :style="{ paddingLeft: `${treeIndent(depth)}px` }"
                @click="tree.press(node)"
                @focus="tree.focusPath.value = node.path"
                @contextmenu.stop
                @dragstart="onDragStart"
                @dragend="onDragEnd"
                @dragenter="onDragEnter"
                @dragover="onDragOver"
                @drop="onDrop"
            >
                <!-- The triangle says the row opens (the whole row does); it stops its click so
                     one click is one toggle. -->
                <button
                    v-if="node.isFolder"
                    type="button"
                    tabindex="-1"
                    class="shrink-0 text-muted-foreground"
                    :aria-label="open ? t('editor.tree.collapse') : t('editor.tree.expand')"
                    @click.stop="tree.setOpen(node, !open)"
                >
                    <component :is="open ? ChevronDown : ChevronRight" class="size-3.5" />
                </button>
                <component :is="icon" v-else class="size-3.5 shrink-0 text-muted-foreground" />

                <TreeNameInput
                    v-if="renaming"
                    :name="node.name"
                    :taken="tree.taken(node)"
                    :label="t('editor.tree.rename')"
                    @submit="tree.rename(node, $event)"
                    @cancel="tree.rename(node)"
                />
                <template v-else>
                    <span class="min-w-0 flex-1 truncate" :class="node.isFolder ? 'font-medium' : ''">{{ node.name }}</span>
                    <TooltipHint v-if="inPdf" :text="t('editor.tree.shownInPdf')" side="right">
                        <Eye class="size-3 shrink-0 text-primary" :aria-label="t('editor.tree.shownInPdf')" data-testid="shown-in-pdf" />
                    </TooltipHint>
                    <TooltipHint v-if="isMain" :text="t('editor.tree.mainFile')" side="right">
                        <Star class="size-3 shrink-0 text-muted-foreground" :aria-label="t('editor.tree.mainFile')" />
                    </TooltipHint>
                    <TooltipHint v-if="node.file?.generated" :text="t('editor.tree.generatedHint', { by: node.file.generated })" side="right">
                        <Lock class="size-3 shrink-0 text-muted-foreground" :aria-label="t('editor.tree.generated')" />
                    </TooltipHint>
                </template>
            </div>
        </ContextMenuTrigger>
        <!-- No focus back to the row on close: "rename" and "new …" put a text field in the tree,
             and the row taking the focus back would leave a field nobody can type in. -->
        <ContextMenuContent class="w-52" @close-auto-focus="(e: Event) => e.preventDefault()">
            <TreeMenuItems :node="node" />
        </ContextMenuContent>
    </ContextMenu>
</template>
