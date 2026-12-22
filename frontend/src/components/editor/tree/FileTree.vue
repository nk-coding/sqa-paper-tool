<script setup lang="ts">
/**
 * The project's files as ONE tree widget (ported from mpa-corpus `ProjectFileTree`): the tree is
 * flattened as it is drawn (`visibleRows`) and drawn as a flat list of rows, each with the guide
 * lines of the open folders it hangs in. State and behaviour are in `useFileTree` / `treeKeys`
 * and reach the rows by injection (`fileTreeKey`).
 *
 * Create, rename (in place), upload (also a .zip, and desktop files dropped on a folder or the
 * empty area), move by drag, delete (confirmed); right-click on a row or the empty area opens
 * the context menu (TreeMenuItems). A .bib's papers move to Literature from there (MoveBibDialog).
 */
import { computed, provide, ref } from "vue";
import { useI18n } from "vue-i18n";
import { FilePlus, FolderPlus, Shapes, Upload, Workflow } from "@lucide/vue";
import { BarAction } from "@/components/layout/bar";
import MoveBibDialog from "@/components/related/MoveBibDialog.vue";
import { ContextMenu, ContextMenuContent, ContextMenuTrigger } from "@/components/ui/context-menu";
import { relatedApi } from "@/lib/relatedApi";
import { useSession } from "../shell/inject";
import PanelHeader from "../shell/PanelHeader.vue";
import FileTreeNode from "./FileTreeNode.vue";
import TreeDeleteDialog from "./TreeDeleteDialog.vue";
import TreeMenuItems from "./TreeMenuItems.vue";
import TreeNewRow from "./TreeNewRow.vue";
import { createTreeActions } from "./treeActions";
import { fileTreeKey, guideLeft } from "./treeContext";
import { useTreeKeys } from "./treeKeys";
import { useFileTree } from "./useFileTree";

const { t } = useI18n();
const session = useSession();
const actions = createTreeActions(session);
const root = ref<HTMLElement | null>(null);
const picker = ref<HTMLInputElement | null>(null);
const uploadDir = ref("");

function requestUpload(dir: string): void {
    uploadDir.value = dir;
    picker.value?.click();
}

const { context: tree, rows, order, byPath, deleting, movingBib, focus } = useFileTree(session, actions, root, requestUpload);
provide(fileTreeKey, tree);
const { onKeydown } = useTreeKeys({ tree, rows, order, byPath, currentPath: focus.currentPath, focusRow: focus.focusRow });

const canEdit = computed(() => session.ctx.canEdit.value);
/** Members only (`movableBib`), so no share link goes along. */
const literature = relatedApi(session.ctx.projectId, null);

function onPicked(e: Event): void {
    const input = e.target as HTMLInputElement;
    if (input.files?.length) void actions.upload([...input.files], uploadDir.value);
    input.value = "";
}

/** Leaving a CHILD fires this on the list too: only a drag that left the list clears the target. */
function onDragLeave(e: DragEvent): void {
    const to = e.relatedTarget as Node | null;
    if (!to || !root.value?.contains(to)) tree.dropDir.value = null;
}
</script>

<template>
    <div class="flex h-full min-h-0 flex-col">
        <PanelHeader :title="t('editor.tree.title')">
            <template v-if="canEdit">
                <BarAction :icon="FilePlus" :label="t('editor.tree.newFile')" :priority="60" @click="tree.act('newFile', null)" />
                <BarAction :icon="Shapes" :label="t('editor.tree.newHylimo')" :priority="40" @click="tree.act('newHylimo', null)" />
                <BarAction :icon="Workflow" :label="t('editor.tree.newDrawio')" :priority="40" @click="tree.act('newDrawio', null)" />
                <BarAction :icon="FolderPlus" :label="t('editor.tree.newFolder')" :priority="50" @click="tree.act('newFolder', null)" />
                <BarAction :icon="Upload" :label="t('editor.tree.uploadFiles')" :tooltip="t('editor.tree.uploadHint')" :priority="45" @click="requestUpload('')" />
            </template>
        </PanelHeader>
        <p v-if="actions.error.value" class="px-3 py-1 text-xs text-destructive">
            {{
                actions.error.value === "invalid"
                    ? t("editor.tree.invalidName")
                    : actions.error.value === "quota"
                      ? t("editor.tree.quotaExceeded")
                      : actions.error.value
            }}
        </p>
        <ContextMenu :open="tree.openMenu.value === ''" @update:open="(o: boolean) => tree.setMenu('', o)">
            <ContextMenuTrigger as-child :disabled="!canEdit">
                <div
                    ref="root"
                    role="tree"
                    tabindex="-1"
                    :aria-label="t('editor.tree.title')"
                    class="min-h-0 flex-1 overflow-auto p-1.5 outline-none"
                    :class="tree.dropDir.value === '' ? 'ring-1 ring-primary ring-inset' : ''"
                    data-testid="file-tree"
                    @keydown="onKeydown"
                    @dragover="tree.dragOver($event, '')"
                    @dragleave="onDragLeave"
                    @drop="tree.drop($event, '')"
                >
                    <div v-for="row in rows" :key="row.key" role="none" class="relative">
                        <!-- The guides of the open folders this row hangs in, one per level, on the
                             middle of each folder's chevron; stacked, they read as one line. Before
                             the row, so a highlighted row paints over them. -->
                        <span
                            v-for="level in row.depth"
                            :key="level"
                            class="pointer-events-none absolute inset-y-0 w-px -translate-x-1/2 bg-border"
                            :style="{ left: `${guideLeft(level)}px` }"
                            aria-hidden="true"
                        />
                        <FileTreeNode v-if="row.kind === 'node'" :node="row.node" :depth="row.depth" />
                        <TreeNewRow v-else :depth="row.depth" :type="row.type" :taken="row.taken" />
                    </div>
                    <p v-if="!rows.length" class="p-3 text-xs text-muted-foreground">{{ t("editor.tree.empty") }}</p>
                </div>
            </ContextMenuTrigger>
            <ContextMenuContent class="w-52" @close-auto-focus="(e: Event) => e.preventDefault()">
                <TreeMenuItems :node="null" />
            </ContextMenuContent>
        </ContextMenu>
        <input ref="picker" type="file" multiple class="hidden" @change="onPicked" />
        <TreeDeleteDialog v-model="deleting" @confirm="(f) => void actions.remove(f)" />
        <MoveBibDialog :open="!!movingBib" :api="literature" :file-id="movingBib?.id ?? null" @update:open="(o) => !o && (movingBib = null)" />
    </div>
</template>
