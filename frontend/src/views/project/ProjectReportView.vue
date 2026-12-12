<script setup lang="ts">
/**
 * A report of the project: Markdown whose `[Source n]` markers stay live pills
 * into the reader. The owner edits the Markdown, shares it with the project's
 * members, deletes it; everyone who can read it exports it (Markdown, BibTeX,
 * LaTeX zip). Back leads to the project's chat.
 */
import { computed, ref, watch } from "vue";
import { useI18n } from "vue-i18n";
import { RouterLink, useRouter } from "vue-router";
import { ArrowLeft, Download, Pencil, Save, Trash2, X } from "@lucide/vue";
import { Button, TooltipButton } from "@/components/ui/button";
import { ResizableHandle, ResizablePanel, ResizablePanelGroup } from "@/components/ui/resizable";
import { Switch } from "@/components/ui/switch";
import AnswerBody from "@/components/chat/AnswerBody.vue";
import SourcesColumn from "@/components/chat/SourcesColumn.vue";
import { useCitedReader } from "@/components/chat/useCitedReader";
import ReaderColumn from "@/components/related/ReaderColumn.vue";
import { useRelatedPapers } from "@/components/related/useRelatedPapers";
import { errorText } from "@/lib/api";
import { reportApi, type ExportFormat } from "@/lib/chatApi";
import type { Report } from "@/lib/chatTypes";
import { useAuthStore } from "@/stores/auth";
import WorkbenchBar from "@/components/editor/shell/WorkbenchBar.vue";

const props = defineProps<{ reportId: string; projectId?: string }>();
const { t } = useI18n();
const router = useRouter();
const auth = useAuthStore();
const { ctx } = useRelatedPapers();
const reader = useCitedReader();

const reportId = computed(() => props.reportId);
const api = computed(() => (ctx.projectId.value ? reportApi(ctx.projectId.value) : null));
const report = ref<Report | null>(null);
const error = ref<string | null>(null);
const editing = ref(false);
const draft = ref("");
const draftTitle = ref("");
const saving = ref(false);

const own = computed(() => !!report.value && report.value.owner_id === auth.me?.id);
const sourceMap = computed(() => new Map((report.value?.sources ?? []).map((s) => [s.no, s])));

watch([reportId, api], async ([id, client]) => {
    error.value = null;
    editing.value = false;
    reader.reset();
    if (!client || !id) return;
    try {
        report.value = await client.get(id);
    } catch (err) {
        error.value = errorText(err);
    }
}, { immediate: true });

function edit() {
    if (!report.value) return;
    draft.value = report.value.markdown;
    draftTitle.value = report.value.title;
    editing.value = true;
}

async function run(fn: (r: Report) => Promise<Report | void>) {
    if (!report.value || !api.value) return;
    try {
        const next = await fn(report.value);
        if (next) report.value = next;
    } catch (err) {
        error.value = errorText(err);
    }
}
async function save() {
    saving.value = true;
    await run(async (r) => {
        const next = await api.value!.update(r.id, { title: draftTitle.value.trim() || r.title, markdown: draft.value });
        editing.value = false;
        return next;
    });
    saving.value = false;
}
const setShared = (all: boolean) => run((r) => api.value!.share(r.id, { all, user_ids: r.shared_with ?? [] }));
function remove() {
    if (!window.confirm(t("reports.confirmDelete"))) return;
    void run(async (r) => {
        await api.value!.remove(r.id);
        await router.push(ctx.to("chat"));
    });
}
function download(format: ExportFormat) {
    if (report.value && api.value) window.location.href = api.value.exportUrl(report.value.id, format);
}
function openCite(no: number) {
    const src = sourceMap.value.get(no);
    if (src) reader.openSource(src);
}
const EXPORTS: { format: ExportFormat; label: string }[] = [
    { format: "md", label: "reports.export.md" },
    { format: "bib", label: "reports.export.bib" },
    { format: "latex", label: "reports.export.latex" },
];
</script>

<template>
    <div class="flex h-full min-h-0 w-full flex-col" data-project-report>
        <WorkbenchBar>
            <RouterLink
                :to="ctx.to('chat', report?.chat_id ? { chatId: report.chat_id } : {})"
                class="flex shrink-0 items-center gap-1 rounded-md text-sm font-semibold text-muted-foreground outline-none hover:text-foreground focus-visible:ring-3 focus-visible:ring-ring/50"
            >
                <ArrowLeft class="size-4" />{{ t("chat.title") }}
            </RouterLink>
            <template v-if="report">
                <span class="h-4 w-px bg-seam" aria-hidden="true" />
                <p class="max-w-[40vw] truncate text-sm font-medium">{{ report.title }}</p>
            </template>
            <div v-if="report" class="ml-auto flex items-center gap-2">
                <label v-if="own" class="flex items-center gap-1.5 text-xs">
                    {{ t("reports.shareAll") }}
                    <Switch :model-value="report.shared_all" @update:model-value="setShared" />
                </label>
                <TooltipButton
                    v-for="e in EXPORTS"
                    :key="e.format"
                    variant="ghost"
                    size="sm"
                    side="bottom"
                    class="h-7 gap-1 text-xs"
                    :tooltip="t('reports.export.hint')"
                    @click="download(e.format)"
                >
                    <Download class="size-3.5" />{{ t(e.label) }}
                </TooltipButton>
                <TooltipButton v-if="own && !editing" variant="ghost" size="icon-sm" class="size-7" side="bottom" :tooltip="t('reports.edit')" @click="edit">
                    <Pencil class="size-4" />
                </TooltipButton>
                <TooltipButton v-if="own" variant="ghost" size="icon-sm" class="size-7" side="bottom" :tooltip="t('shell.common.delete')" @click="remove">
                    <Trash2 class="size-4" />
                </TooltipButton>
            </div>
        </WorkbenchBar>

        <p v-if="error || reader.notice.value" class="px-3 pb-1 text-xs text-destructive">{{ error || reader.notice.value }}</p>

        <ResizablePanelGroup v-if="report" direction="horizontal" auto-save-id="sqa-papers-report-columns" class="min-h-0 flex-1 gap-0">
            <ResizablePanel id="report" :order="1" :default-size="reader.readerPaper.value ? 44 : 70" :min-size="30" class="sheet flex min-h-0 flex-col overflow-hidden">
                <div v-if="editing" class="flex min-h-0 flex-1 flex-col gap-2 p-4">
                    <input
                        v-model="draftTitle"
                        class="h-9 rounded-md border border-input bg-background px-3 text-sm font-medium outline-none focus-visible:border-ring focus-visible:ring-3 focus-visible:ring-ring/50"
                    />
                    <textarea
                        v-model="draft"
                        class="min-h-0 flex-1 resize-none rounded-md border border-input bg-background p-3 font-mono text-xs leading-relaxed outline-none focus-visible:border-ring focus-visible:ring-3 focus-visible:ring-ring/50"
                    />
                    <p class="text-[11px] text-muted-foreground">{{ t("reports.editHint") }}</p>
                    <div class="flex gap-2">
                        <Button size="sm" :disabled="saving" @click="save"><Save class="size-3.5" />{{ t("shell.common.save") }}</Button>
                        <Button size="sm" variant="outline" @click="editing = false"><X class="size-3.5" />{{ t("shell.common.cancel") }}</Button>
                    </div>
                </div>
                <div v-else class="min-h-0 flex-1 overflow-y-auto">
                    <div class="mx-auto max-w-3xl px-6 py-5">
                        <AnswerBody :text="report.markdown" :sources="sourceMap" @cite="openCite" />
                    </div>
                </div>
            </ResizablePanel>
            <ResizableHandle gap />
            <ResizablePanel id="sources" :order="2" :default-size="reader.readerPaper.value ? 22 : 30" :min-size="16" class="sheet flex min-h-0 flex-col overflow-hidden">
                <div class="flex h-10 shrink-0 items-center bg-panel-header px-3 text-xs font-medium">
                    {{ t("chat.sources.title", { n: report.sources?.length ?? 0 }) }}
                </div>
                <SourcesColumn :sources="report.sources ?? []" :active-no="reader.activeNo.value" @open="reader.openSource" />
            </ResizablePanel>
            <template v-if="reader.readerPaper.value">
                <ResizableHandle gap />
                <ResizablePanel id="reader" :order="3" :default-size="34" :min-size="20" class="sheet flex min-h-0 flex-col overflow-hidden">
                    <ReaderColumn :paper="reader.readerPaper.value" @close="reader.close" />
                </ResizablePanel>
            </template>
        </ResizablePanelGroup>
    </div>
</template>
