<script setup lang="ts">
/**
 * The paper selected in the side-panel list, in the main area: PDF (citation focus,
 * search, selection popover) beside the extracted structure. `?item=<key>` opens the item (agent
 * deep links, search hits). Editors flip the confidential flag and give a
 * missing-PDF paper its PDF by drop; "Cite" inserts `\cite{key}` at the cursor
 * of the open editor, or copies it when no editor is open. Editors drag a PDF text selection or a
 * structure row into the manuscript to cite it with the item as evidence (`useEvidenceDrag`).
 * "BibTeX" opens the paper's entry in sqa-refs.bib (`PaperBibtexDialog`). "Overview" (first in the bar)
 * leads back to the Literature overview (search in papers, references).
 */
import { computed, ref, watch } from "vue";
import { useI18n } from "vue-i18n";
import { useRoute, useRouter } from "vue-router";
import { Braces, Check, ChevronLeft, Lock, Quote } from "@lucide/vue";
import { Button } from "@/components/ui/button";
import { DropdownMenuItem } from "@/components/ui/dropdown-menu";
import { BarItem } from "@/components/layout/bar";
import { ResizableHandle, ResizablePanel, ResizablePanelGroup } from "@/components/ui/resizable";
import { Switch } from "@/components/ui/switch";
import { TooltipHint } from "@/components/ui/tooltip";
import FileDrop from "@/components/common/FileDrop.vue";
import PdfViewer from "@/components/pdf/PdfViewer.vue";
import { versionedUrl } from "@/components/pdf/upload";
import StructurePanel from "@/components/paper/StructurePanel.vue";
import MetaParts from "@/components/related/MetaParts.vue";
import RelatedStatePill from "@/components/related/RelatedStatePill.vue";
import ShowListButton from "@/components/related/ShowListButton.vue";
import { useEvidenceDrag } from "@/components/related/useEvidenceDrag";
import { useRelatedPapers } from "@/components/related/useRelatedPapers";
import type { SelectedPassage } from "@/components/pdf/selectionDrag";
import { errorText } from "@/lib/api";
import { authorShort, copyText, paperTitle } from "@/lib/paper";
import { PAPER_COLUMNS_SAVE_ID } from "@/lib/storageKeys";
import { usePdfStore } from "@/stores/pdf";
import type { Structure } from "@/types";
import WorkbenchBar from "@/components/editor/shell/WorkbenchBar.vue";
import PaperBibtexDialog from "@/components/related/PaperBibtexDialog.vue";
import { confirmUnflag } from "@/lib/confidentialConfirm";

const props = defineProps<{ paperId: string; projectId?: string; token?: string }>();
const { t } = useI18n();
const route = useRoute();
const router = useRouter();
const pdf = usePdfStore();
const { ctx, store } = useRelatedPapers();

const paperId = computed(() => props.paperId);
const paper = computed(() => store.byId(paperId.value));
const structure = ref<Structure | null>(null);
const structureError = ref<string | null>(null);
const error = ref<string | null>(null);

async function loadStructure() {
    const api = ctx.api.value;
    structure.value = null;
    if (!api || !paper.value?.current_file_id || ctx.guest) return;
    try {
        structure.value = await api.structure(paperId.value);
        structureError.value = null;
    } catch (err) {
        structureError.value = errorText(err);
    }
    await focusFromQuery();
}
watch(() => [paperId.value, paper.value?.current_file_id, paper.value?.state, ctx.api.value] as const, loadStructure, { immediate: true });

/** `?item=fig:3`: open the item, unless a citation click already pointed the reader at this paper. */
async function focusFromQuery() {
    const key = typeof route.query.item === "string" ? route.query.item : null;
    const api = ctx.api.value;
    if (!key || !api || pdf.focus?.kind === paperId.value) return;
    try {
        const item = await api.item(paperId.value, key);
        if (item.locator) pdf.openAt(paperId.value, item.locator.page, { rects: item.locator.rects, quote: item.text ?? undefined });
    } catch {
        /* unknown key: the reader just opens */
    }
}

const pdfUrl = computed(() => {
    const p = paper.value;
    return p?.current_file_id && ctx.api.value ? versionedUrl(ctx.api.value.pdfUrl(p.id), p.current_file_id) : null;
});
const imageUrl = (key: string) => ctx.api.value?.itemImageUrl(paperId.value, key) ?? "";

async function setConfidential(value: boolean) {
    const p = paper.value;
    if (!value && p?.confidential && !(await confirmUnflag("paper", p.title || p.ref || ""))) return;
    try {
        store.upsert(await ctx.api.value!.update(paperId.value, { confidential: value, confirm: !value }));
    } catch (err) {
        error.value = errorText(err);
    }
}

const uploading = ref(false);
async function upload(files: File[]) {
    if (!files[0] || !ctx.canEdit.value) return;
    uploading.value = true;
    try {
        store.upsert((await ctx.api.value!.upload(files[0], { paperId: paperId.value })).paper);
    } catch (err) {
        error.value = t("library.add.uploadFailed", { detail: errorText(err) });
    } finally {
        uploading.value = false;
    }
}

const drag = useEvidenceDrag();
/** A selected passage of the PDF: its sentence is looked up by its text when it is dropped. */
function dragPassage(e: DragEvent, p: SelectedPassage) {
    if (paper.value) drag.start(e, { id: paper.value.id, ref: paper.value.ref }, { key: "", text: p.text, kind: "sentence" }, p.pageFrom);
}

const toOverview = () => void router.push(ctx.to("related"));

const bibtexOpen = ref(false);
const cited = ref<"inserted" | "copied" | null>(null);
async function cite() {
    const key = paper.value?.key;
    if (!key) return;
    const text = `\\cite{${key}}`;
    cited.value = ctx.insertIntoEditor(text) ? "inserted" : (await copyText(text)) ? "copied" : null;
    window.setTimeout(() => (cited.value = null), 1500);
}
</script>

<template>
    <div class="flex h-full min-h-0 w-full flex-col" data-related-paper>
        <WorkbenchBar>
            <!-- Back to the Literature overview (its tabs vanish while a paper is open); the side panel
                 stays the paper list (ShowListButton brings it back when folded). -->
            <BarItem :priority="95"><ShowListButton /></BarItem>
            <BarItem :priority="94" compact>
                <template #default="{ compact }">
                    <TooltipHint :text="t('library.paper.overviewHint')">
                        <Button size="sm" variant="ghost" class="h-7 gap-1 px-2 text-xs" :aria-label="compact ? t('library.paper.overview') : undefined" data-paper-overview @click="toOverview">
                            <ChevronLeft class="size-3.5" /><template v-if="!compact">{{ t("library.paper.overview") }}</template>
                        </Button>
                    </TooltipHint>
                </template>
                <template #menu>
                    <DropdownMenuItem @select="toOverview"><ChevronLeft />{{ t("library.paper.overview") }}</DropdownMenuItem>
                </template>
            </BarItem>
            <template v-if="paper">
                <BarItem :priority="90" :flex="112">
                    <div class="min-w-0">
                        <p class="truncate text-sm leading-tight font-medium">{{ paperTitle(paper) }}</p>
                        <p class="truncate text-[11px] leading-tight text-muted-foreground">
                            <MetaParts :parts="[{ text: authorShort(paper.authors) }, { text: paper.year }, { text: paper.ref, mono: true }, { text: paper.key, mono: true }]" />
                        </p>
                    </div>
                </BarItem>
                <BarItem :priority="20" hideable><RelatedStatePill :state="paper.state" /></BarItem>
            </template>
            <div v-if="paper" class="ml-auto flex shrink-0 items-center gap-3">
                <BarItem v-if="ctx.canEdit.value" v-slot="{ compact }" :priority="60" compact>
                    <TooltipHint :text="paper.confidential_locked ? t('library.unflag.locked') : t('library.row.confidentialHint')">
                        <label class="flex items-center gap-1.5 text-xs">
                            <Lock class="size-3.5 text-muted-foreground" /><span :class="compact && 'sr-only'">{{ t("library.row.confidential") }}</span>
                            <Switch :model-value="paper.confidential" :disabled="paper.confidential_locked" @update:model-value="setConfidential" />
                        </label>
                    </TooltipHint>
                </BarItem>
                <BarItem :priority="50" compact>
                    <template #default="{ compact }">
                        <TooltipHint :text="t('library.bibtex.actionHint')">
                            <Button size="sm" variant="outline" class="h-7 text-xs" :aria-label="compact ? t('library.bibtex.action') : undefined" data-paper-bibtex-open @click="bibtexOpen = true">
                                <Braces class="size-3.5" /><template v-if="!compact">{{ t("library.bibtex.action") }}</template>
                            </Button>
                        </TooltipHint>
                    </template>
                    <template #menu>
                        <DropdownMenuItem @select="bibtexOpen = true"><Braces />{{ t("library.bibtex.action") }}</DropdownMenuItem>
                    </template>
                </BarItem>
                <BarItem v-if="paper.key && !ctx.guest" :priority="70" compact>
                    <template #default="{ compact }">
                        <TooltipHint :text="t('library.paper.citeHint', { cite: `\\cite{${paper.key}}` })">
                            <Button size="sm" variant="outline" class="h-7 text-xs" :aria-label="compact ? t('library.paper.cite') : undefined" data-cite @click="cite">
                                <Check v-if="cited" class="size-3.5" /><Quote v-else class="size-3.5" />
                                <template v-if="!compact">{{ cited ? t(`library.paper.${cited}`) : t("library.paper.cite") }}</template>
                            </Button>
                        </TooltipHint>
                    </template>
                    <template #menu>
                        <DropdownMenuItem @select="cite"><Quote />{{ t("library.paper.cite") }}</DropdownMenuItem>
                    </template>
                </BarItem>
            </div>
        </WorkbenchBar>
        <PaperBibtexDialog v-model:open="bibtexOpen" :paper-id="paper?.id ?? null" />

        <p v-if="error" class="px-3 pb-1 text-xs text-destructive">{{ error }}</p>
        <div v-if="!paper" class="sheet flex flex-1 items-center justify-center p-6 text-sm text-muted-foreground">
            {{ store.loading || !store.papers.length && !store.error ? t("shell.common.loading") : t("library.paper.notInProject") }}
        </div>

        <div v-else-if="ctx.guest" class="sheet flex flex-1 items-center justify-center p-6 text-sm text-muted-foreground">
            {{ t("library.paper.membersOnly") }}
        </div>
        <ResizablePanelGroup v-else direction="horizontal" :auto-save-id="PAPER_COLUMNS_SAVE_ID" class="min-h-0 flex-1 gap-0">
            <ResizablePanel :default-size="62" :min-size="30" class="sheet flex min-h-0 flex-col overflow-hidden">
                <FileDrop :label="t('library.row.dropPdf')" :disabled="!ctx.canEdit.value" class="flex min-h-0 flex-1 flex-col" @files="upload">
                    <PdfViewer v-if="pdfUrl" :kind="paper.id" :label="paper.ref" :url="pdfUrl" :active="true" @drag-passage="dragPassage" />
                    <div v-else class="flex flex-1 items-center justify-center p-6 text-center text-sm text-muted-foreground">
                        {{ uploading ? t("shell.common.loading") : ctx.canEdit.value ? t("library.paper.noPdf") : t("library.paper.noPdfReadOnly") }}
                    </div>
                </FileDrop>
            </ResizablePanel>
            <ResizableHandle gap />
            <ResizablePanel :default-size="38" :min-size="20" class="sheet flex min-h-0 flex-col overflow-hidden">
                <StructurePanel :paper-id="paper.id" :structure="structure" :error="structureError" :image-url="imageUrl" />
            </ResizablePanel>
        </ResizablePanelGroup>
    </div>
</template>
