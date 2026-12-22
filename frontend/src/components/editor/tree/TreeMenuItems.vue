<script setup lang="ts">
/**
 * The file tree's context menu entries, for a row (`node`) or the empty area below the rows
 * (`node` null = the project root). Creating goes into the row's folder (a file's parent) and
 * happens in place, in a new row. Viewers get the read-only entries (copy path, download).
 */
import { computed, inject } from "vue";
import { useI18n } from "vue-i18n";
import { BookUp, Copy, Download, FilePlus, FolderPlus, Pencil, Shapes, Star, Trash2, Upload, Workflow } from "@lucide/vue";
import { ContextMenuItem, ContextMenuSeparator, ContextMenuShortcut } from "@/components/ui/context-menu";
import { downloadFile } from "@/lib/download";
import { copyText } from "@/lib/paper";
import { baseName, type TreeNode } from "@/lib/writing/tree";
import { isTexPath } from "../latex/project";
import { useSession } from "../shell/inject";
import { fileTreeKey } from "./treeContext";

const props = defineProps<{ node: TreeNode | null }>();
const { t } = useI18n();
const session = useSession();
const tree = inject(fileTreeKey)!;

const canEdit = computed(() => tree.canEdit.value);
const file = computed(() => props.node?.file ?? null);
const isFile = computed(() => !!file.value && file.value.kind !== "folder");
const canSetMain = computed(() => canEdit.value && isFile.value && isTexPath(file.value!.path) && file.value!.path !== tree.mainPath.value);
const mutable = computed(() => !!props.node && tree.mutable(props.node));

function download(): void {
    const f = file.value;
    if (f) void downloadFile(session.api.rawUrl(f.id, f.updated_at), baseName(f.path));
}
</script>

<template>
    <template v-if="canEdit">
        <ContextMenuItem @select="tree.act('newFile', node)"><FilePlus />{{ t("editor.tree.newFile") }}</ContextMenuItem>
        <ContextMenuItem @select="tree.act('newHylimo', node)"><Shapes />{{ t("editor.tree.newHylimo") }}</ContextMenuItem>
        <ContextMenuItem @select="tree.act('newDrawio', node)"><Workflow />{{ t("editor.tree.newDrawio") }}</ContextMenuItem>
        <ContextMenuItem @select="tree.act('newFolder', node)"><FolderPlus />{{ t("editor.tree.newFolder") }}</ContextMenuItem>
        <ContextMenuItem @select="tree.act('upload', node)"><Upload />{{ t("editor.tree.upload") }}</ContextMenuItem>
    </template>
    <template v-if="node">
        <ContextMenuSeparator v-if="canEdit" />
        <ContextMenuItem @select="copyText(node.path)"><Copy />{{ t("editor.tree.copyPath") }}</ContextMenuItem>
        <ContextMenuItem v-if="isFile" @select="download"><Download />{{ t("editor.tree.download") }}</ContextMenuItem>
        <ContextMenuItem v-if="canSetMain" @select="session.updateProject({ main_path: file!.path })"><Star />{{ t("editor.tree.setMain") }}</ContextMenuItem>
        <ContextMenuItem v-if="tree.movableBib(node)" data-tree-move-bib @select="tree.act('moveBib', node)"><BookUp />{{ t("editor.tree.moveBib") }}</ContextMenuItem>
        <template v-if="mutable">
            <ContextMenuSeparator />
            <ContextMenuItem @select="tree.act('rename', node)">
                <Pencil />{{ t("editor.tree.rename") }}<ContextMenuShortcut>F2</ContextMenuShortcut>
            </ContextMenuItem>
            <ContextMenuItem variant="destructive" @select="tree.act('delete', node)">
                <Trash2 />{{ t("shell.common.delete") }}<ContextMenuShortcut>{{ t("editor.tree.deleteKey") }}</ContextMenuShortcut>
            </ContextMenuItem>
        </template>
    </template>
</template>
