<script setup lang="ts">
import { computed, ref, toRef } from "vue";
import { useI18n } from "vue-i18n";
import PdfViewer from "@/components/pdf/PdfViewer.vue";
import { useProjectShell } from "@/components/layout/projectShell";
import type { PdfSelection } from "@/components/pdf/selection";
import PdfDraftActions from "@/components/editor/pdf/PdfDraftActions.vue";
import PdfCiteCard from "@/components/editor/pdf/PdfCiteCard.vue";
import { useProjectCiteHover } from "@/components/editor/pdf/projectCiteHover";
import { projectMacroTexts } from "@/components/editor/pdf/projectMacroTexts";
import { loadSyncTex } from "@/lib/synctex";
import { highlightLines } from "@/lib/annotations/review";
import type { DraftKind } from "@/lib/annotations/store";
import type { VerifyItem } from "@/lib/annotations/types";
import DocumentLegend from "./DocumentLegend.vue";
import { useDocumentMarks } from "./useDocumentMarks";
import { useMarkAllClaims, useSentenceMark, type SentenceView } from "./useSentenceMark";
import { useVerifyPdfDrafts } from "./useVerifyPdfDrafts";

/**
 * The sentence in its source: a few lines around it, the sentence marked, file and line on top. In
 * the "pdf" view the compiled manuscript instead, at the sentence, its words marked (claim tone);
 * without a PDF or SyncTeX for it, the source with a short hint. A text selection in that PDF offers
 * comment / link claim / suggest edit as in the editor's PDF (useVerifyPdfDrafts); the form opens in
 * the Verify view (`drafts.draft`, shown by VerifyView), notices go to `notice`. The PDF takes the
 * height the parent gives the pane (`showPdf` tells VerifyView to give it the free height of its column).
 * With `listed` (the desktop queue) and "Mark all claims" on (ADR 9), the PDF also marks every listed
 * item in its state's colour (useDocumentMarks), the current one ringed, with a legend above it:
 * the coverage of the manuscript. Pointing at a mark emits `itemHover`, clicking one `itemClick` (the
 * queue selects it). A sentence the PDF does not place (its file is not typeset, or it is newer than
 * the build) shows as source with a note.
 */
const props = defineProps<{ item: VerifyItem; view: SentenceView; projectId: string; listed?: readonly VerifyItem[] }>();
const emit = defineEmits<{ notice: [key: string]; drafted: []; itemHover: [id: string | null]; itemClick: [id: string] }>();
const { t } = useI18n();
const lines = computed(() => (props.item.context ? highlightLines(props.item.context, props.item.anchor.quote) : []));
const { pdfUrl, synctexUrl, positionsUrl, session, mark, state } = useSentenceMark(toRef(props, "item"), toRef(props, "view"));
const viewer = ref<InstanceType<typeof PdfViewer> | null>(null);
const cite = useProjectCiteHover({
    session: () => session.value,
    syncTex: () => (synctexUrl.value ? loadSyncTex(synctexUrl.value) : Promise.reject(new Error("no synctex"))),
    scale: () => viewer.value?.scale ?? 0,
});
const drafts = useVerifyPdfDrafts({ session, synctexUrl, positionsUrl, macros: () => projectMacroTexts(session.value), flash: (key) => emit("notice", key) });
const markAll = useMarkAllClaims();
/** Every listed claim is marked: the desktop queue's PDF view with "Mark all claims" on. */
const coverage = computed(() => props.view === "pdf" && !!props.listed && markAll.value);
const doc = useDocumentMarks({
    session: useProjectShell()?.session ?? computed(() => null), synctexUrl, positionsUrl,
    listed: () => props.listed ?? [], enabled: () => coverage.value && !!pdfUrl.value,
});

async function pick(kind: DraftKind, selection: () => PdfSelection | null, close: () => void) {
    const sel = selection();
    close();
    if (sel && (await drafts.start(kind, sel))) emit("drafted");
}

/** With every claim marked, the current one is ringed, not filled: its state's colour stays readable,
 *  its underline goes (`rings`), so the ring is the only line around it. */
const shownMark = computed(() => (coverage.value && mark.value ? { ...mark.value, tone: "current" as const, rings: props.item.id } : mark.value));
const showPdf = computed(() => props.view === "pdf" && !!pdfUrl.value && !!mark.value && state.value !== "none");
/** Why the PDF view shows the source: no compiled PDF yet, or this sentence is not in it. */
const fallback = computed(() => (props.view !== "pdf" || state.value !== "none" ? null : pdfUrl.value && synctexUrl.value ? "notInPdf" : "noPdf"));
defineExpose({ draft: drafts.draft, showPdf });
</script>

<template>
    <section class="flex flex-col gap-1.5" data-verify-sentence :data-verify-view="showPdf ? 'pdf' : 'source'">
        <!-- One line whatever the path, so the PDF below starts at the same height for every item. -->
        <p class="flex min-w-0 shrink-0 items-center gap-2 text-[11px] whitespace-nowrap text-muted-foreground">
            <span class="font-medium uppercase tracking-wide">{{ t("annotations.verify.inContext") }}</span>
            <span class="min-w-0 truncate font-mono">{{ item.anchor.path }}<template v-if="item.context">:{{ item.context.line }}</template></span>
        </p>
        <DocumentLegend v-if="showPdf && listed" v-model:mark-all="markAll" :counts="doc.counts.value" />
        <div
            v-if="showPdf"
            class="flex min-h-0 flex-1 flex-col overflow-hidden rounded-md"
            data-verify-sentence-pdf
            @pointermove="cite.onPointerMove"
            @pointerleave="cite.onPointerLeave"
        >
            <PdfViewer
                ref="viewer"
                :kind="`project:${projectId}:verify`"
                :url="pdfUrl"
                :active="true"
                :mark="shownMark"
                :items="coverage ? doc.marks.value : undefined"
                keep-view
                framed
                @item-hover="(id) => emit('itemHover', id)"
                @item-click="(id) => emit('itemClick', id)"
                @link-hover="cite.onLinkHover"
            >
                <template #selection-actions="{ selection, close }">
                    <PdfDraftActions :kinds="drafts.kinds.value" @pick="(k) => pick(k, selection, close)" />
                </template>
            </PdfViewer>
            <PdfCiteCard :card="cite.card.value" :can-open="true" @open="cite.open" @enter="cite.cardEnter" @leave="cite.cardLeave" />
        </div>
        <template v-else>
            <p v-if="fallback" class="text-[11px] text-muted-foreground" data-verify-pdf-fallback>{{ t(`annotations.verify.view.${fallback}`, { path: item.anchor.path }) }}</p>
            <div v-if="lines.length" class="overflow-x-auto rounded-md bg-muted/50 py-1.5 font-mono text-xs leading-5">
                <div v-for="l in lines" :key="l.no" class="flex">
                    <span class="w-10 shrink-0 pr-2 text-right text-muted-foreground select-none">{{ l.no }}</span>
                    <span class="min-w-0 pr-3 whitespace-pre-wrap break-words"><template v-for="(p, n) in l.parts" :key="n"><mark v-if="p.hit" class="rounded-sm bg-accent-blue/20 text-foreground" data-verify-hit>{{ p.text }}</mark><template v-else>{{ p.text }}</template></template></span>
                </div>
            </div>
            <p v-else class="rounded-md bg-muted/50 px-3 py-2 text-xs">
                <span class="block">{{ item.anchor.quote }}</span>
                <span class="mt-1 block text-muted-foreground">{{ t("annotations.verify.orphaned") }}</span>
            </p>
        </template>
    </section>
</template>
