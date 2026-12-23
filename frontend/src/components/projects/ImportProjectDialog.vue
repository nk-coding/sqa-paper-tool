<script setup lang="ts">
/**
 * "Import project" on the project list (ADR 8): choose or drop a `.sqaproj.zip` or an ordinary LaTeX ZIP
 * (Overleaf's download; its result is LatexImportReport) (`file`: one dropped on
 * the list, imported as soon as the dialog opens), upload it, follow the import
 * job, then read what happened (people restored as members, invited, or kept only by name; rows left
 * out; embeddings) and open the new project. Any signed-in user imports, always as a new project of
 * their own.
 */
import { computed, onBeforeUnmount, ref, watch } from "vue";
import { useI18n } from "vue-i18n";
import { useRouter } from "vue-router";
import { FolderOpen, Upload } from "@lucide/vue";
import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { errorText } from "@/lib/api";
import { archiveApi, droppedCount, followJob, unmatched, type ArchiveJob, type ArchivePerson, type ImportReport } from "@/lib/projectArchive";
import FileDrop from "@/components/common/FileDrop.vue";
import ArchiveProgress from "./ArchiveProgress.vue";
import LatexImportReport from "./LatexImportReport.vue";
import { isProjectZip } from "./archiveFile";

const props = defineProps<{ file?: File | null }>();
const open = defineModel<boolean>("open", { required: true });
const emit = defineEmits<{ imported: [] }>();
const { t } = useI18n();
const router = useRouter();

const picker = ref<HTMLInputElement | null>(null);
const uploading = ref(false);
const job = ref<ArchiveJob | null>(null);
const error = ref("");
let stop = new AbortController();
const running = computed(() => uploading.value || (!!job.value && ["queued", "running"].includes(job.value.status)));
const done = computed(() => (job.value?.status === "done" ? job.value.report ?? null : null));
const latex = computed(() => (done.value?.kind === "latex" ? done.value : null));
const report = computed(() => (done.value && done.value.kind !== "latex" ? (done.value as ImportReport) : null));
const names = (people: ArchivePerson[]) => people.map((p) => p.display_name || p.username).join(", ");

watch(open, (now) => {
    if (now) return;
    stop.abort();
    stop = new AbortController();
    job.value = null;
    error.value = "";
});
onBeforeUnmount(() => stop.abort());
watch(() => [open.value, props.file] as const, ([on, file]) => on && file && !running.value && void start(file), { immediate: true });

function picked(e: Event) {
    const input = e.target as HTMLInputElement;
    const file = input.files?.[0];
    input.value = "";
    if (file) void start(file);
}
/** A ZIP dropped on the dialog (while nothing runs). */
function dropped(files: File[]) {
    const file = files.find(isProjectZip);
    if (file && !running.value) void start(file);
}

async function start(file: File) {
    error.value = "";
    job.value = null;
    uploading.value = true;
    try {
        const { id } = await archiveApi.startImport(file);
        uploading.value = false;
        const ended = await followJob(() => archiveApi.importStatus(id), (j) => (job.value = j), { signal: stop.signal });
        if (ended?.status === "failed") error.value = (ended.problems ?? []).join(" ") || t("editor.archive.failed");
        if (ended?.status === "done") emit("imported");
    } catch (err) {
        error.value = errorText(err);
    } finally {
        uploading.value = false;
    }
}

async function openProject() {
    if (!done.value) return;
    const projectId = done.value.project.id;
    open.value = false;
    await router.push({ name: "project", params: { projectId } });
}
</script>

<template>
    <Dialog v-model:open="open">
        <DialogContent class="max-h-[90vh] max-w-lg overflow-auto" data-testid="import-project-dialog">
            <DialogHeader>
                <DialogTitle>{{ t("editor.archive.importTitle") }}</DialogTitle>
                <DialogDescription>{{ t("editor.archive.importHint") }}</DialogDescription>
            </DialogHeader>
            <input ref="picker" type="file" accept=".zip,application/zip" class="hidden" data-import-file @change="picked" />
            <ArchiveProgress v-if="running" :job="job" :uploading="uploading" />
            <FileDrop v-else-if="!done" any-file :label="t('editor.archive.drop')" data-import-drop @files="dropped">
                <p class="rounded-md border border-dashed px-3 py-6 text-center text-xs text-muted-foreground">{{ t("editor.archive.dropHere") }}</p>
            </FileDrop>
            <LatexImportReport v-else-if="latex" :report="latex" data-import-report />
            <div v-else-if="report" class="space-y-2 text-xs" data-import-report>
                <p class="text-sm font-medium">{{ t("editor.archive.imported", { title: report.project.title }) }}</p>
                <p v-if="report.trusted" class="text-muted-foreground">{{ t(`editor.archive.trust.${report.trust}`) }}</p>
                <p v-else class="rounded-md bg-muted px-3 py-2" data-import-untrusted>{{ t("editor.archive.untrusted") }}</p>
                <p v-if="report.members.length">{{ t("editor.archive.members", { names: names(report.members) }) }}</p>
                <p v-if="report.invited.length" data-import-invited>{{ t("editor.archive.invited", { names: names(report.invited) }) }}</p>
                <p v-if="unmatched(report).length" data-import-by-name>{{ t("editor.archive.byName", { names: names(unmatched(report)) }) }}</p>
                <p v-if="droppedCount(report)" class="text-muted-foreground">{{ t("editor.archive.dropped", { n: droppedCount(report) }, droppedCount(report)) }}</p>
                <p v-if="report.embeddings === 'queued'" class="text-muted-foreground">{{ t("editor.archive.embeddings") }}</p>
            </div>
            <p v-if="error" class="text-xs text-destructive" data-import-error>{{ error }}</p>
            <DialogFooter>
                <Button variant="outline" @click="open = false">{{ done ? t("shell.common.close") : t("shell.common.cancel") }}</Button>
                <Button v-if="done" data-import-open @click="openProject"><FolderOpen />{{ t("editor.archive.open") }}</Button>
                <Button v-else :disabled="running" data-import-choose @click="picker?.click()"><Upload />{{ t("editor.archive.choose") }}</Button>
            </DialogFooter>
        </DialogContent>
    </Dialog>
</template>
