<script setup lang="ts">
/**
 * Project settings, Export (ADR 8; owners only): the whole project to one file — files with their
 * history, papers with their PDFs and analysis, confidential ones included, sources, claims, comments,
 * chats, builds and the git history. Starts a job, shows its progress and offers the file when it is
 * ready; the server keeps it for a day and hands it only to the owner who started it.
 */
import { computed, onBeforeUnmount, ref } from "vue";
import { useI18n } from "vue-i18n";
import { Download, PackageOpen } from "@lucide/vue";
import { Button } from "@/components/ui/button";
import { useProjectShell } from "@/components/layout/projectShell";
import ArchiveProgress from "@/components/projects/ArchiveProgress.vue";
import { errorText } from "@/lib/api";
import { formatBytes } from "@/lib/format";
import { archiveApi, followJob, type ArchiveJob } from "@/lib/projectArchive";

const { t, locale } = useI18n();
const shell = useProjectShell()!;
const project = computed(() => shell.project.value);
const job = ref<ArchiveJob | null>(null);
const running = ref(false);
const error = ref("");
const stop = new AbortController();
onBeforeUnmount(() => stop.abort());

async function start() {
    if (!project.value) return;
    const id = project.value.id;
    error.value = "";
    running.value = true;
    job.value = null;
    try {
        const { id: jobId } = await archiveApi.startExport(id);
        const done = await followJob(() => archiveApi.exportStatus(id, jobId), (j) => (job.value = j), { signal: stop.signal });
        if (done?.status === "failed") error.value = (done.problems ?? []).join(" ") || t("editor.archive.failed");
    } catch (err) {
        error.value = errorText(err);
    } finally {
        running.value = false;
    }
}

async function download() {
    if (!project.value || !job.value) return;
    try {
        await archiveApi.download(project.value.id, job.value);
    } catch (err) {
        error.value = errorText(err);
    }
}
</script>

<template>
    <section v-if="project && shell.role.value === 'owner' && !shell.guest" class="space-y-3" data-testid="project-export">
        <div>
            <h2 class="text-sm font-semibold">{{ t("editor.archive.exportTitle") }}</h2>
            <p class="text-xs text-muted-foreground">{{ t("editor.archive.exportHint") }}</p>
        </div>
        <p class="rounded-md bg-muted px-3 py-2 text-xs" data-export-confidential>{{ t("editor.archive.confidential") }}</p>
        <ArchiveProgress v-if="running" :job="job" />
        <div v-else-if="job?.status === 'done'" class="flex items-center gap-3" data-export-ready>
            <p class="min-w-0 flex-1 text-xs text-muted-foreground">
                {{ t("editor.archive.ready", { size: formatBytes(job.size ?? 0, locale) }) }}
            </p>
            <Button size="sm" data-export-download @click="download"><Download />{{ t("editor.archive.download") }}</Button>
        </div>
        <Button v-if="!running" variant="outline" size="sm" data-export-start @click="start">
            <PackageOpen />{{ job?.status === "done" ? t("editor.archive.exportAgain") : t("editor.archive.export") }}
        </Button>
        <p v-if="error" class="text-xs text-destructive">{{ error }}</p>
    </section>
</template>
