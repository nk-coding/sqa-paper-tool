<script setup lang="ts">
/** Project settings, last part: archive / restore (editors), archive automatically (owner, AutoArchiveSettings)
 *  and delete with a confirm (owner). */
import { computed, ref } from "vue";
import { useI18n } from "vue-i18n";
import { useRouter } from "vue-router";
import { Archive, ArchiveRestore, Trash2 } from "@lucide/vue";
import {
    AlertDialog, AlertDialogAction, AlertDialogCancel, AlertDialogContent, AlertDialogDescription, AlertDialogFooter,
    AlertDialogHeader, AlertDialogTitle,
} from "@/components/ui/alert-dialog";
import { Button } from "@/components/ui/button";
import { useProjectShell } from "@/components/layout/projectShell";
import { errorText } from "@/lib/api";
import { projectsApi } from "@/lib/writing/api";
import AutoArchiveSettings from "./AutoArchiveSettings.vue";

const { t } = useI18n();
const router = useRouter();
const shell = useProjectShell()!;
const project = computed(() => shell.project.value);
const confirmDelete = ref(false);
const error = ref<string | null>(null);

async function setArchived(archived: boolean) {
    error.value = null;
    await shell.session.value?.updateProject({ archived });
}

async function remove() {
    if (!project.value) return;
    try {
        await projectsApi.remove(project.value.id);
        await router.push({ name: "projects" });
    } catch (err) {
        error.value = errorText(err);
    }
}
</script>

<template>
    <section v-if="project && shell.canEdit.value" class="space-y-3" data-testid="danger-zone">
        <h2 class="text-sm font-semibold">{{ t("editor.settings.danger") }}</h2>
        <ul class="divide-y rounded-lg border">
            <li class="flex items-center gap-3 px-3 py-2">
                <p class="min-w-0 flex-1 text-xs text-muted-foreground">{{ project.archived ? t("editor.settings.restoreHint") : t("editor.settings.archiveHint") }}</p>
                <Button v-if="project.archived" variant="outline" size="sm" @click="setArchived(false)"><ArchiveRestore />{{ t("editor.projects.restore") }}</Button>
                <Button v-else variant="outline" size="sm" @click="setArchived(true)"><Archive />{{ t("editor.projects.archive") }}</Button>
            </li>
            <AutoArchiveSettings />
            <li v-if="shell.role.value === 'owner'" class="flex items-center gap-3 px-3 py-2">
                <p class="min-w-0 flex-1 text-xs text-muted-foreground">{{ t("editor.projects.deleteText", { title: project.title }) }}</p>
                <Button variant="outline" size="sm" class="text-destructive" @click="confirmDelete = true"><Trash2 />{{ t("shell.common.delete") }}</Button>
            </li>
        </ul>
        <p v-if="error" class="text-xs text-destructive">{{ error }}</p>
        <AlertDialog v-model:open="confirmDelete">
            <AlertDialogContent>
                <AlertDialogHeader>
                    <AlertDialogTitle>{{ t("editor.projects.deleteTitle") }}</AlertDialogTitle>
                    <AlertDialogDescription>{{ t("editor.projects.deleteText", { title: project.title }) }}</AlertDialogDescription>
                </AlertDialogHeader>
                <AlertDialogFooter>
                    <AlertDialogCancel>{{ t("shell.common.cancel") }}</AlertDialogCancel>
                    <AlertDialogAction class="bg-destructive text-white hover:bg-destructive/90" @click="remove">{{ t("shell.common.delete") }}</AlertDialogAction>
                </AlertDialogFooter>
            </AlertDialogContent>
        </AlertDialog>
    </section>
</template>
