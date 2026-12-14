<script setup lang="ts">
/**
 * A file or folder while it is still only a name (ported from mpa-corpus `TreeNewRow`). It
 * stands in the group it will belong to, at the level it will sit at, which answers "where will
 * it end up?" by existing; it is the same field a rename uses.
 */
import { computed, inject } from "vue";
import { useI18n } from "vue-i18n";
import { FileText, Folder, Shapes, Workflow } from "@lucide/vue";
import TreeNameInput from "./TreeNameInput.vue";
import { fileTreeKey, treeIndent, type Creating } from "./treeContext";

const props = defineProps<{ depth: number; type: Creating["type"]; taken: string[] }>();
const { t } = useI18n();
const tree = inject(fileTreeKey)!;
const look = computed(() => ({
    text: { icon: FileText, label: t("editor.tree.newFile"), placeholder: t("editor.tree.fileName") },
    hylimo: { icon: Shapes, label: t("editor.tree.newHylimo"), placeholder: t("editor.tree.diagramName") },
    drawio: { icon: Workflow, label: t("editor.tree.newDrawio"), placeholder: t("editor.tree.diagramName") },
    folder: { icon: Folder, label: t("editor.tree.newFolder"), placeholder: t("editor.tree.folderName") },
})[props.type]);
</script>

<template>
    <div class="flex h-7 items-center gap-1.5 rounded-md pr-2" :style="{ paddingLeft: `${treeIndent(depth)}px` }">
        <component :is="look.icon" class="size-3.5 shrink-0 text-muted-foreground" />
        <TreeNameInput
            name=""
            nested
            :taken="taken"
            :label="look.label"
            :placeholder="look.placeholder"
            @submit="tree.create($event)"
            @cancel="tree.create()"
        />
    </div>
</template>
