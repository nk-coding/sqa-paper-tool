<script setup lang="ts">
/** Confirms deleting a file or folder (the one dialog left: naming happens in the tree's rows). */
import { computed } from "vue";
import { useI18n } from "vue-i18n";
import {
    AlertDialog, AlertDialogAction, AlertDialogCancel, AlertDialogContent, AlertDialogDescription, AlertDialogFooter,
    AlertDialogHeader, AlertDialogTitle,
} from "@/components/ui/alert-dialog";
import type { EditorFile } from "@/lib/writing/types";

const file = defineModel<EditorFile | null>({ required: true });
const emit = defineEmits<{ confirm: [file: EditorFile] }>();
const { t } = useI18n();

const open = computed({
    get: () => file.value !== null,
    set: (v) => !v && (file.value = null),
});

function confirm(): void {
    if (file.value) emit("confirm", file.value);
    file.value = null;
}
</script>

<template>
    <AlertDialog v-model:open="open">
        <AlertDialogContent>
            <AlertDialogHeader>
                <AlertDialogTitle>{{ t("editor.tree.deleteTitle") }}</AlertDialogTitle>
                <AlertDialogDescription>
                    {{ file ? t(file.kind === "folder" ? "editor.tree.deleteFolder" : "editor.tree.deleteFile", { path: file.path }) : "" }}
                </AlertDialogDescription>
            </AlertDialogHeader>
            <AlertDialogFooter>
                <AlertDialogCancel>{{ t("shell.common.cancel") }}</AlertDialogCancel>
                <AlertDialogAction class="bg-destructive text-white hover:bg-destructive/90" @click="confirm">{{ t("shell.common.delete") }}</AlertDialogAction>
            </AlertDialogFooter>
        </AlertDialogContent>
    </AlertDialog>
</template>
