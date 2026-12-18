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
import { ArrowLeft, Download, Pencil, Save, Share2, Trash2, X } from "@lucide/vue";
import { BarAction, BarItem } from "@/components/layout/bar";
import { DropdownMenuItem } from "@/components/ui/dropdown-menu";
import { TooltipHint } from "@/components/ui/tooltip";
import { Button, TooltipButton } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { ResizableHandle, ResizablePanel, ResizablePanelGroup } from "@/components/ui/resizable";
import { Switch } from "@/components/ui/switch";
import { Textarea } from "@/components/ui/textarea";
import Findable from "@/components/common/find/Findable.vue";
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
            <BarItem :priority="95">
                <RouterLink
                    :to="ctx.to('chat', report?.chat_id ? { chatId: report.chat_id } : {})"
                    class="flex items-center gap-1 rounded-md text-sm font-semibold text-muted-foreground outline-none hover:text-foreground focus-visible:ring-3 focus-visible:ring-ring/50"
                >
                    <ArrowLeft class="size-4" />{{ t("chat.title") }}
                </RouterLink>
            </BarItem>
            <BarItem v-if="report" :priority="90" :flex="112" class="gap-2">
                <span class="h-4 w-px shrink-0 bg-seam" aria-hidden="true" />
                <p class="max-w-[40vw] min-w-0 truncate text-sm font-medium">{{ report.title }}</p>
            </BarItem>
            <div v-if="report" class="ml-auto flex shrink-0 items-center gap-2">
                <BarItem v-if="own" v-slot="{ compact }" :priority="60" compact>
                    <TooltipHint :text="compact ? t('reports.shareAll') : null" side="bottom">
                        <label class="flex items-center gap-1.5 text-xs">
                            <Share2 v-if="compact" class="size-3.5 text-muted-foreground" aria-hidden="true" />
                            <span :class="compact && 'sr-only'">{{ t("reports.shareAll") }}</span>
                            <Switch :model-value="report.shared_all" @update:model-value="setShared" />
                        </label>
                    </TooltipHint>
                </BarItem>
                <BarItem v-for="e in EXPORTS" :key="e.format" :priority="40">
                    <TooltipButton variant="ghost" size="sm" side="bottom" class="h-7 gap-1 text-xs" :tooltip="t('reports.export.hint')" @click="download(e.format)">
                        <Download class="size-3.5" />{{ t(e.label) }}
                    </TooltipButton>
                    <template #menu><DropdownMenuItem @select="download(e.format)"><Download />{{ t(e.label) }}</DropdownMenuItem></template>
                </BarItem>
                <BarAction v-if="own && !editing" :icon="Pencil" :label="t('reports.edit')" :priority="70" class="size-7" @click="edit" />
                <BarAction v-if="own" :icon="Trash2" :label="t('shell.common.delete')" :priority="45" class="size-7" @click="remove" />
            </div>
        </WorkbenchBar>

        <p v-if="error || reader.notice.value" class="px-3 pb-1 text-xs text-destructive">{{ error || reader.notice.value }}</p>

        <ResizablePanelGroup v-if="report" direction="horizontal" auto-save-id="sqa-papers-report-columns" class="min-h-0 flex-1 gap-0">
            <ResizablePanel id="report" :order="1" :default-size="reader.readerPaper.value ? 44 : 70" :min-size="30" class="sheet flex min-h-0 flex-col overflow-hidden">
                <div v-if="editing" class="flex min-h-0 flex-1 flex-col gap-2 p-4">
                    <Input v-model="draftTitle" class="font-medium" />
                    <Textarea v-model="draft" class="min-h-0 flex-1 resize-none p-3 font-mono text-xs leading-relaxed md:text-xs" />
                    <p class="text-[11px] text-muted-foreground">{{ t("reports.editHint") }}</p>
                    <div class="flex gap-2">
                        <Button size="sm" :disabled="saving" @click="save"><Save class="size-3.5" />{{ t("shell.common.save") }}</Button>
                        <Button size="sm" variant="outline" @click="editing = false"><X class="size-3.5" />{{ t("shell.common.cancel") }}</Button>
                    </div>
                </div>
                <Findable v-else class="min-h-0 flex-1">
                    <div class="min-h-0 flex-1 overflow-y-auto">
                        <div class="mx-auto max-w-3xl px-6 py-5">
                            <AnswerBody :text="report.markdown" :sources="sourceMap" @cite="openCite" />
                        </div>
                    </div>
                </Findable>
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
