<script setup lang="ts">
/**
 * A paper row's actions, once for both of its menus (the "…" button's dropdown and the right-click
 * context menu): BibTeX entry (everyone), upload the PDF where it is missing, add or edit the note,
 * confidential on/off, remove (editors).
 */
import { useI18n } from "vue-i18n";
import { Braces, FileUp, Lock, LockOpen, StickyNote, Trash2 } from "@lucide/vue";
import { ContextMenuItem, ContextMenuSeparator } from "@/components/ui/context-menu";
import { DropdownMenuItem, DropdownMenuSeparator } from "@/components/ui/dropdown-menu";
import type { ProjectPaper } from "@/types";

const props = defineProps<{ menu: "dropdown" | "context"; paper: ProjectPaper; canEdit: boolean; needsPdf: boolean }>();
const emit = defineEmits<{ bibtex: []; upload: []; note: []; confidential: []; remove: [] }>();
const { t } = useI18n();
const Item = props.menu === "context" ? ContextMenuItem : DropdownMenuItem;
const Separator = props.menu === "context" ? ContextMenuSeparator : DropdownMenuSeparator;
</script>

<template>
    <component :is="Item" data-row-bibtex @select="emit('bibtex')"><Braces />{{ t("library.bibtex.menu") }}</component>
    <component :is="Item" v-if="needsPdf" data-row-upload @select="emit('upload')"><FileUp />{{ t("library.row.uploadPdf") }}</component>
    <template v-if="canEdit">
        <component :is="Item" data-row-note @select="emit('note')"><StickyNote />{{ paper.note ? t("library.row.editNote") : t("library.row.addNote") }}</component>
        <component :is="Item" v-if="!paper.confidential_locked" data-confidential :data-on="paper.confidential || undefined" @select="emit('confidential')">
            <template v-if="paper.confidential"><LockOpen />{{ t("library.row.confidentialUnmark") }}</template>
            <template v-else><Lock />{{ t("library.row.confidentialOff") }}</template>
        </component>
        <component :is="Separator" />
        <component :is="Item" variant="destructive" data-row-remove @select="emit('remove')"><Trash2 />{{ t("library.row.remove") }}</component>
    </template>
</template>
