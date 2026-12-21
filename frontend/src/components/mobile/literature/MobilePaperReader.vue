<script setup lang="ts">
/**
 * A paper of the literature on a phone (ADR 7 §3): **Text** (the default; the extracted structure
 * reflowed, evidence the project cites marked, figures full screen on tap) or **PDF** (pinch zoom),
 * the outline in a sheet, and "Ask the agent" (a new chat scoped to the paper); the switch and the
 * ask share one slim bar above the paper (ReaderBar). A paper without a PDF says so and lets an
 * editor upload one; a PDF whose analysis is still running or failed opens in the PDF view, the Text
 * view saying why it is empty. `?item=<key>`
 * (search hits, citations, agent links) opens the item in either view. Share-link guests read no paper,
 * as on the desktop.
 */
import { TooltipHint } from "@/components/ui/tooltip";
import { computed, ref, watch } from "vue";
import { useI18n } from "vue-i18n";
import { useRoute, useRouter } from "vue-router";
import { ListTree, Upload } from "@lucide/vue";
import { Button } from "@/components/ui/button";
import { Sheet } from "@/components/ui/sheet";
import { useAnnotations } from "@/components/editor/annotations/useAnnotations";
import PaperPdf from "@/components/related/citations/PaperPdf.vue";
import { versionedUrl } from "@/components/pdf/upload";
import { useRelatedPapers } from "@/components/related/useRelatedPapers";
import { errorText } from "@/lib/api";
import { authorShort, paperTitle } from "@/lib/paper";
import { useChatStore } from "@/stores/chat";
import { usePdfStore } from "@/stores/pdf";
import type { OutlineEntry, TextBlock } from "@/types";
import MobileTopBar from "../MobileTopBar.vue";
import PaperText from "./PaperText.vue";
import ReaderBar from "./ReaderBar.vue";
import { evidenceMarks, placeFloats, type EvidenceMark, type FloatBlock, type ReaderMode } from "./readerText";

const { t } = useI18n();
const route = useRoute();
const router = useRouter();
const pdf = usePdfStore();
const chat = useChatStore();
const a = useAnnotations();
const { ctx, store } = useRelatedPapers();

const paperId = computed(() => String(route.params.paperId ?? ""));
const paper = computed(() => store.byId(paperId.value));
const ready = computed(() => paper.value?.state === "ready" && !!paper.value.current_file_id);
const hasPdf = computed(() => !!paper.value?.current_file_id);
/** Text while there is text to read, else the PDF; chosen per paper, so an analysis finishing
 *  while the PDF is read does not switch the view under the reader. */
const mode = ref<ReaderMode>("text");
watch(() => [paperId.value, !!paper.value] as const, () => (mode.value = ready.value || !hasPdf.value ? "text" : "pdf"), { immediate: true });
const meta = computed(() => {
    const p = paper.value;
    return p ? [authorShort(p.authors), p.year, p.key && `[${p.key}]`].filter(Boolean).join(" · ") : "";
});

const blocks = ref<TextBlock[] | null>(null);
const textError = ref<string | null>(null);
async function loadText() {
    const api = ctx.api.value;
    blocks.value = null;
    textError.value = null;
    if (!api || !ready.value || ctx.guest) return;
    try {
        blocks.value = placeFloats(await api.text(paperId.value));
    } catch (err) {
        textError.value = errorText(err);
    }
}
watch(() => [paperId.value, paper.value?.current_file_id, ready.value, ctx.api.value] as const, loadText, { immediate: true });
const marks = computed(() => (blocks.value ? evidenceMarks(blocks.value, a.store.claims, paperId.value) : new Map<string, EvidenceMark>()));
const imageUrl = (key: string) => ctx.api.value?.itemImageUrl(paperId.value, key) ?? "";
const pdfUrl = computed(() => {
    const p = paper.value;
    return p?.current_file_id && ctx.api.value ? versionedUrl(ctx.api.value.pdfUrl(p.id), p.current_file_id) : null;
});

/** `?item=`: the text scrolls to it; the PDF opens at its page with its rects painted. */
const focus = ref<string | null>(null);
async function focusItem(key: string | null) {
    focus.value = key;
    const api = ctx.api.value;
    if (!key || !api || !ready.value) return;
    const item = await api.item(paperId.value, key).catch(() => null);
    if (item?.locator) pdf.openAt(paperId.value, item.locator.page, { rects: item.locator.rects, quote: item.text ?? undefined });
}
watch(() => [route.query.item, ready.value] as const, ([key]) => void focusItem(typeof key === "string" ? key : null), { immediate: true });

const outlineOpen = ref(false);
const outline = ref<OutlineEntry[] | null>(null);
watch(outlineOpen, async (open) => {
    if (!open || outline.value || !ctx.api.value) return;
    outline.value = (await ctx.api.value.structure(paperId.value).catch(() => null))?.outline ?? [];
});
function goTo(entry: OutlineEntry) {
    outlineOpen.value = false;
    focus.value = entry.key;
    if (entry.locator?.page) pdf.openAt(paperId.value, entry.locator.page, {});
}

const figure = ref<FloatBlock | null>(null);
const figureOpen = computed({ get: () => !!figure.value, set: (on: boolean) => void (on || (figure.value = null)) });
const openEvidence = (mark: EvidenceMark) => a.store.focusItem("claim", mark.claimIds[0], false);

/** An editor's PDF for a paper without one (as the desktop reader's drop zone). */
const picker = ref<HTMLInputElement | null>(null);
const uploading = ref(false);
const uploadError = ref<string | null>(null);
async function picked(e: Event) {
    const input = e.target as HTMLInputElement;
    const file = input.files?.[0];
    input.value = "";
    if (!file || !ctx.api.value || !ctx.canEdit.value) return;
    uploading.value = true;
    uploadError.value = null;
    try {
        store.upsert((await ctx.api.value.upload(file, { paperId: paperId.value })).paper);
    } catch (err) {
        uploadError.value = t("library.add.uploadFailed", { detail: errorText(err) });
    } finally {
        uploading.value = false;
    }
}

function ask() {
    chat.reset();
    void router.push(ctx.to("chat", {}, { papers: paperId.value }));
}
</script>

<template>
    <div class="flex min-h-0 flex-1 flex-col" data-mobile-screen="paper">
        <MobileTopBar :title="paper ? paperTitle(paper) : t('shell.project.related')" :subtitle="meta" :back="ctx.to('related')" :back-label="t('mobile.top.back')">
            <template v-if="ready && !ctx.guest" #action>
                <TooltipHint :text="t('mobile.reader.outline')" side="bottom">
                    <button type="button" class="flex size-11 shrink-0 items-center justify-center rounded-md" :aria-label="t('mobile.reader.outline')" data-reader-outline @click="outlineOpen = true">
                        <ListTree class="size-5" />
                    </button>
                </TooltipHint>
            </template>
        </MobileTopBar>
        <div class="sheet mx-1.5 mb-1.5 flex min-h-0 flex-1 flex-col overflow-hidden">
            <p v-if="!paper" class="p-6 text-sm text-muted-foreground">{{ store.loading ? t("shell.common.loading") : t("library.paper.notInProject") }}</p>
            <p v-else-if="ctx.guest" class="p-6 text-sm text-muted-foreground">{{ t("library.paper.membersOnly") }}</p>
            <div v-else-if="!hasPdf" class="flex flex-col items-start gap-3 p-6 text-sm text-muted-foreground" data-reader-no-pdf>
                <p>{{ ctx.canEdit.value ? t("mobile.reader.noPdf") : t("library.paper.noPdfReadOnly") }}</p>
                <template v-if="ctx.canEdit.value">
                    <Button variant="outline" size="sm" :disabled="uploading" data-reader-upload @click="picker?.click()">
                        <Upload />{{ uploading ? t("shell.common.loading") : t("library.row.uploadPdf") }}
                    </Button>
                    <input ref="picker" type="file" accept="application/pdf,.pdf" class="hidden" @change="picked" />
                </template>
                <p v-if="uploadError" class="text-destructive">{{ uploadError }}</p>
            </div>
            <template v-else>
                <ReaderBar v-model="mode" @ask="ask" />
                <div v-if="mode === 'text'" class="min-h-0 flex-1 overflow-y-auto">
                    <p v-if="!ready" class="p-6 text-sm text-muted-foreground" data-reader-not-analysed>
                        {{ paper.state === "failed" ? t("mobile.reader.failed") : t("mobile.reader.notReady") }}
                    </p>
                    <p v-else-if="textError" class="p-6 text-sm text-destructive">{{ textError }}</p>
                    <p v-else-if="!blocks" class="p-6 text-sm text-muted-foreground">{{ t("shell.common.loading") }}</p>
                    <PaperText v-else :paper-id="paperId" :blocks="blocks" :marks="marks" :image-url="imageUrl" :focus="focus" @figure="(b) => (figure = b)" @evidence="openEvidence" />
                </div>
                <div v-else class="flex min-h-0 flex-1 flex-col">
                    <PaperPdf v-if="pdfUrl" :paper-id="paperId" :label="paper.ref" :url="pdfUrl" :active="true" touch keep-view />
                </div>
            </template>
        </div>
        <Sheet v-model:open="outlineOpen" :title="t('mobile.reader.outline')">
            <p v-if="!outline" class="p-4 text-sm text-muted-foreground">{{ t("shell.common.loading") }}</p>
            <ul v-else class="divide-y divide-border" data-reader-outline-list>
                <li v-for="o in outline" :key="o.key">
                    <button type="button" class="flex min-h-11 w-full items-center gap-2 px-4 py-2 text-left text-sm" :style="{ paddingLeft: `${1 + ((o.level ?? 1) - 1) * 0.75}rem` }" @click="goTo(o)">
                        <span class="min-w-0 flex-1">{{ o.label || o.key }}</span>
                        <span v-if="o.locator?.page" class="shrink-0 text-xs text-muted-foreground tabular-nums">{{ t("chat.page", { page: o.locator.page }) }}</span>
                    </button>
                </li>
            </ul>
        </Sheet>
        <Sheet v-model:open="figureOpen" :title="figure?.label || figure?.key || ''" full>
            <div v-if="figure" class="space-y-2 p-3" data-figure-sheet>
                <img :src="imageUrl(figure.key)" :alt="figure.label || figure.key" class="w-full rounded-md bg-white object-contain" />
                <p class="text-sm leading-snug text-muted-foreground">{{ figure.caption }}</p>
            </div>
        </Sheet>
    </div>
</template>
