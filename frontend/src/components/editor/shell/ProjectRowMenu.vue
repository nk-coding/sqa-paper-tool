<script setup lang="ts">
/** Row actions of a project in the list: copy (owner, ADR 3 §7), archive / restore (editors), delete with confirm (owner). */
import { ref } from "vue";
import { useI18n } from "vue-i18n";
import { Archive, ArchiveRestore, CopyPlus, Ellipsis, Trash2 } from "@lucide/vue";
import {
    AlertDialog, AlertDialogAction, AlertDialogCancel, AlertDialogContent, AlertDialogDescription, AlertDialogFooter,
    AlertDialogHeader, AlertDialogTitle,
} from "@/components/ui/alert-dialog";
import { TooltipButton } from "@/components/ui/button";
import { DropdownMenu, DropdownMenuContent, DropdownMenuItem, DropdownMenuTrigger } from "@/components/ui/dropdown-menu";
import type { ProjectSummary } from "@/lib/writing/types";

const props = defineProps<{ project: ProjectSummary }>();
const emit = defineEmits<{ act: [action: "archive" | "restore" | "delete" | "copy"] }>();
const { t } = useI18n();
const confirmDelete = ref(false);
const canArchive = () => props.project.role === "owner" || props.project.role === "editor";
</script>

<template>
    <DropdownMenu>
        <DropdownMenuTrigger as-child>
            <TooltipButton variant="ghost" size="icon-sm" align="end" :tooltip="t('editor.projects.actions')">
                <Ellipsis class="size-4" />
            </TooltipButton>
        </DropdownMenuTrigger>
        <DropdownMenuContent align="end">
            <DropdownMenuItem v-if="project.role === 'owner'" @select="emit('act', 'copy')"><CopyPlus />{{ t("editor.copy.title") }}</DropdownMenuItem>
            <template v-if="canArchive()">
                <DropdownMenuItem v-if="project.archived" @select="emit('act', 'restore')"><ArchiveRestore />{{ t("editor.projects.restore") }}</DropdownMenuItem>
                <DropdownMenuItem v-else @select="emit('act', 'archive')"><Archive />{{ t("editor.projects.archive") }}</DropdownMenuItem>
            </template>
            <DropdownMenuItem v-if="project.role === 'owner'" variant="destructive" @select="confirmDelete = true">
                <Trash2 />{{ t("shell.common.delete") }}
            </DropdownMenuItem>
        </DropdownMenuContent>
    </DropdownMenu>
    <AlertDialog v-model:open="confirmDelete">
        <AlertDialogContent>
            <AlertDialogHeader>
                <AlertDialogTitle>{{ t("editor.projects.deleteTitle") }}</AlertDialogTitle>
                <AlertDialogDescription>{{ t("editor.projects.deleteText", { title: project.title }) }}</AlertDialogDescription>
            </AlertDialogHeader>
            <AlertDialogFooter>
                <AlertDialogCancel>{{ t("shell.common.cancel") }}</AlertDialogCancel>
                <AlertDialogAction class="bg-destructive text-white hover:bg-destructive/90" @click="emit('act', 'delete')">{{ t("shell.common.delete") }}</AlertDialogAction>
            </AlertDialogFooter>
        </AlertDialogContent>
    </AlertDialog>
</template>
