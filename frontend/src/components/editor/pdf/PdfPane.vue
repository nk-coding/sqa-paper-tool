<script setup lang="ts">
/**
 * The PDF of the latest build that produced one (a failed build keeps the previous
 * PDF on screen; a new build keeps zoom and scroll position), with SyncTeX both ways:
 * forward requests from the editor mark the line along its words (like a margin item; SyncTeX's own
 * box only as the fallback), a double-click on a page
 * opens the source at that place. The selected review-margin item (or the draft being written) is
 * marked over its passage (reviewMark.ts). A text selection offers what the editor's selection menu
 * offers (comment, link claim, suggest edit): the passage is found in the source and drafted there
 * (useSelectionDrafts.ts).
 *
 * In the PDF layout, with the review margin on, the review rail sits right of the viewer: every item
 * of the document level with where its passage is typed (ReviewMargin with `pdf`, ADR 5), and every
 * card's passage marked faintly in the PDF (hovering one marks its card, clicking it focuses the
 * card). A selection's comment, claim or suggestion then opens as a draft card in that rail, the
 * source opened in the background (useSelectionDrafts). Items of files that are not open are marked
 * and placed from the server's text (useDocumentTexts).
 *
 * One top bar only: the viewer's own controls (page, zoom, fit, search, download), on the header
 * band and as high as the editor's tab strip; a running build (spinner) and a newer build than the
 * one shown (its status pill) sit at the bar's left end, "Open in a separate window" at its right end.
 * Notices float over the page area.
 *
 * With the PDF in its own window (pdfWindowEditor.ts, docs/develop/pdf-window.md) the pane is
 * collapsed and has no viewer, but keeps working for the window: forward search, the review mark,
 * double-clicks and selection drafts there go through it (pdfWindowBridge.ts), its notices go there.
 */
import { computed, ref, shallowRef, watch } from "vue";
import { useI18n } from "vue-i18n";
import { PictureInPicture2 } from "@lucide/vue";
import PdfViewer from "@/components/pdf/PdfViewer.vue";
import { forwardSearch, inverseSearch, loadSyncTex } from "@/lib/synctex";
import { loadPositions } from "@/lib/positions/load";
import type { EditorLayout } from "@/lib/writing/prefs";
import { useAnnotationsStore } from "@/lib/annotations/store";
import { usePdfStore } from "@/stores/pdf";
import { useSession } from "../shell/inject";
import { useShownBuild } from "../shell/builds";
import PdfBuildState from "./PdfBuildState.vue";
import { bridgePdfWindow } from "./pdfWindowBridge";
import type { PdfMark } from "@/components/pdf/mark";
import { cursorLineTarget, markOf, useReviewMark } from "./reviewMark";
import { pdfPointOf, textAroundPoint } from "./textAtPoint";
import { useSelectionDrafts } from "./useSelectionDrafts";
import { useDocumentTexts } from "./useDocumentTexts";
import { useItemMarks, usePdfPlaces, usePdfSources } from "./usePdfPlaces";
import { hoveredItem } from "../annotations/editor/hover";
import { documentEntries } from "@/lib/annotations/marginEntries";
import ReviewMargin from "../annotations/ReviewMargin.vue";
import MarginResizeHandle from "../annotations/margin/MarginResizeHandle.vue";
import { marginWidthStyle } from "@/lib/annotations/marginWidth";
import type { PdfRail } from "../annotations/margin/geometry";
import { reviewMargin } from "@/lib/annotations/margin";
import PdfDraftActions from "./PdfDraftActions.vue";
import { TooltipButton } from "@/components/ui/button";
import type { PagePoint, PdfSelection } from "@/components/pdf/selection";
import type { DraftKind } from "@/lib/annotations/store";
import { findByPath } from "@/lib/writing/tree";
import { latexProject } from "../latex/project";
import { citeCardOf } from "../latex/citeCard";
import { citeKeysOnLine, useCiteHover } from "./citeHover";
import PdfCiteCard from "./PdfCiteCard.vue";

const { t } = useI18n();
const session = useSession();
const pdfStore = usePdfStore();
const viewer = ref<InstanceType<typeof PdfViewer> | null>(null);
const notice = ref<string | null>(null);

const kind = `project:${session.ctx.projectId}`;
const pdfWindow = session.pdfWindow;
const detached = pdfWindow.detached;
/** The build whose PDF is shown: the latest one that has a PDF (also while a newer one runs or failed). */
const shown = useShownBuild(session.builds.pdfBuild);
/** The marks follow the layout; the PDF window shows the PDF whatever the layout here is. */
const markLayout = computed<EditorLayout>(() => (detached.value ? "both" : session.layout.value));

const pdfUrl = computed(() => (shown.value ? session.api.pdfUrl(shown.value.number) : null));
const synctexUrl = computed(() => (shown.value?.synctex_url ? session.api.synctexUrl(shown.value.number) : null));
/** The shown build's exact positions (its position build), when it has one. */
const positionsUrl = computed(() => (shown.value?.positions ? session.api.positionsUrl(shown.value.number) : null));
const filename = computed(() => `${session.ctx.title.value || "output"}.pdf`);

async function syncTex() {
    if (!synctexUrl.value) throw new Error("no synctex");
    return loadSyncTex(synctexUrl.value);
}

const annotations = useAnnotationsStore();
const texts = useDocumentTexts({
    // An editor that has not synced yet has an empty Y.Text: not its text (the server's is read instead).
    live: (fileId) => session.ctx.getYText(fileId)?.toString() || null,
    version: (fileId) => session.files.value.find((f) => f.id === fileId)?.updated_at ?? null,
    fetchText: async (fileId, version) => {
        const res = await fetch(session.api.rawUrl(fileId, version), { credentials: "include" });
        if (!res.ok) throw new Error(`HTTP ${res.status}`);
        return res.text();
    },
});
const textOf = texts.textOf;
const reviewMark = useReviewMark({ source: annotations, layout: markLayout, synctexUrl, positionsUrl, textOf, texts: texts.arrived });

/** The review rail beside the PDF (PDF layout, margin on); kept mounted once shown, like the editor's. */
const railShown = computed(() => session.layout.value === "pdf" && !detached.value && reviewMargin.open && !!pdfUrl.value);
const railMounted = ref(false);
watch(railShown, (v) => v && (railMounted.value = true), { immediate: true });
const railSources = { sources: usePdfSources({ positionsUrl, synctexUrl, enabled: () => railShown.value }), textOf, textsArrived: texts.arrived, enabled: () => railShown.value };
/** Drafts from a PDF selection; with the rail shown they open in it, the source in the background. */
const drafts = useSelectionDrafts({ session, syncTex, positionsUrl, flash, inRail: () => railShown.value });
const rail: PdfRail = {
    viewer: computed(() => viewer.value?.geometry ?? null),
    places: usePdfPlaces({ ...railSources, items: annotations }),
    draftPlace: drafts.draftPlace,
};
/** The rail's cards (as ReviewMargin lists them), each marked faintly over its passage: hover marks the card, a click focuses it. */
const railListed = computed(() => documentEntries(annotations, reviewMargin.filter, reviewMargin.showResolved, reviewMargin.group).placed);
const itemMarks = useItemMarks({ ...railSources, listed: () => railListed.value, liveRange: (id) => annotations.liveRange(id) });

function onItemHover(key: string | null) {
    hoveredItem.value = key;
}

function onItemClick(key: string) {
    const e = railListed.value.find((x) => x.key === key);
    if (e) annotations.focusItem(e.kind, key, false);
}
/** The last forward search's line, until a margin item is selected (that mark takes over). */
const cursorMark = shallowRef<PdfMark | null>(null);
watch([() => annotations.focus, () => annotations.draft], () => (cursorMark.value = null));
const mark = computed(() => cursorMark.value ?? reviewMark.value);

/** The forward-searched line as a mark (exact from the build's positions, else word-matched); null when
 *  its source is not open or has no boxes. */
async function lineMark(sync: Awaited<ReturnType<typeof syncTex>>, path: string, line: number, nonce: number): Promise<PdfMark | null> {
    const file = session.ctx.files.value.find((f) => f.path === path);
    const text = file ? textOf(file.id) : null;
    const target = text === null ? null : cursorLineTarget(path, text, line, nonce);
    if (!target) return null;
    const positions = positionsUrl.value ? await loadPositions(positionsUrl.value) : null;
    return markOf(sync, target, positions);
}

/** A notice over the PDF: here, or in the PDF window while that shows it. */
function flash(key: string) {
    if (detached.value) return pdfWindow.notice(key);
    notice.value = t(key);
    window.setTimeout(() => (notice.value = null), 3000);
}

watch(
    () => session.pdfRequest.value,
    async (req) => {
        if (!req) return;
        try {
            const sync = await syncTex();
            const marked = await lineMark(sync, req.path, req.line, -req.nonce); // own nonce range: never equals a margin item's
            if (marked) {
                cursorMark.value = marked;
                return;
            }
            const pos = forwardSearch(sync, req.path, req.line);
            if (!pos) flash("editor.pdf.notFound");
            else if (detached.value) pdfWindow.reveal({ page: pos.page, rects: [pos.rect] });
            else pdfStore.openAt(kind, pos.page, { rects: [pos.rect] });
        } catch {
            flash("editor.pdf.noSynctex");
        }
    },
);

/** The PDF in a window of its own (a blocked pop-up says so). */
function openWindow() {
    if (!pdfWindow.open()) flash("editor.pdfWindow.blocked");
}

function draftFrom(kind: DraftKind, selection: () => PdfSelection | null, close: () => void) {
    const sel = selection();
    close();
    if (sel) void drafts.start(kind, sel);
}

function onDblClick(e: MouseEvent) {
    const point = pdfPointOf(e, viewer.value?.scale ?? 0);
    if (point) void inverseAt(point, textAroundPoint(e.clientX, e.clientY));
}

/** Inverse search from a point on a page (here or in the PDF window), refined by the text around it. */
async function inverseAt(point: PagePoint, around: { before: string; after: string }) {
    try {
        const src = inverseSearch(await syncTex(), point.page, point.x, point.y);
        if (src) await session.revealFromPdf(src.input, src.line, around.before, around.after);
        else flash("editor.pdf.notFound");
    } catch {
        flash("editor.pdf.noSynctex");
    }
}

/** Hovering a citation shows the cited paper (citeHover.ts); without hyperref's links SyncTeX finds the \cite. */
const latex = latexProject(session.ctx);
const cite = useCiteHover({
    async entries(keys) {
        await latex.loadBib();
        return keys.map((k) => citeCardOf(k, latex.bibEntry(k)));
    },
    async keysAt(point) {
        const src = inverseSearch(await syncTex(), point.page, point.x, point.y);
        const file = src && findByPath(session.files.value, src.input);
        const entry = file && latex.entries.value.get(file.id);
        return entry && src ? citeKeysOnLine(entry.structure.cites, src.line) : null;
    },
    scale: () => viewer.value?.scale ?? 0,
});

function openCited(paperRef: string) {
    cite.dismiss();
    session.ctx.openPaperItem(paperRef);
}

bridgePdfWindow({
    link: pdfWindow, mark, shown, kinds: drafts.kinds, inverse: inverseAt,
    draft: (k, sel) => drafts.start(k, sel),
    reopenAt: (page) => pdfStore.openAt(kind, page),
});
</script>

<template>
    <div class="flex h-full min-h-0 flex-col" data-testid="pdf-pane">
        <div v-if="!pdfUrl" class="h-10 shrink-0 bg-tab-band" />
        <div class="flex min-h-0 flex-1">
            <div class="relative flex min-h-0 min-w-0 flex-1 flex-col" @dblclick="onDblClick" @pointermove="cite.onPointerMove" @pointerleave="cite.onPointerLeave">
                <PdfViewer v-if="pdfUrl && !detached" ref="viewer" :kind="kind" :label="session.ctx.title.value" :url="pdfUrl" :active="true" :filename="filename" :mark="mark" :items="itemMarks" keep-view @item-hover="onItemHover" @item-click="onItemClick" @link-hover="cite.onLinkHover">
                    <template #toolbar-status>
                        <PdfBuildState :builds="session.builds" :shown="shown" :on-open-problems="() => (session.problemsOpen.value = true)" />
                    </template>
                    <template #toolbar-actions>
                        <TooltipButton v-if="pdfWindow.supported" variant="ghost" size="icon-sm" :tooltip="t('editor.pdfWindow.open')" data-pdf-window-open @click="openWindow">
                            <PictureInPicture2 class="size-4" />
                        </TooltipButton>
                    </template>
                    <template #selection-actions="{ selection, close }">
                        <PdfDraftActions :kinds="drafts.kinds.value" @pick="(k) => draftFrom(k, selection, close)" />
                    </template>
                </PdfViewer>
                <div v-else-if="!detached" class="flex flex-1 items-center justify-center p-6 text-center text-sm text-muted-foreground">
                    {{ session.builds.running.value ? t("editor.build.compiling") : t("editor.pdf.compileFirst") }}
                </div>
                <PdfCiteCard :card="cite.card.value" :can-open="true" @open="openCited" @enter="cite.cardEnter" @leave="cite.cardLeave" />
                <div class="pointer-events-none absolute top-12 right-3 flex items-center gap-2 text-xs">
                    <span v-if="notice" class="rounded-full bg-popover px-2.5 py-1 text-muted-foreground shadow-sm ring-1 ring-border">{{ notice }}</span>
                </div>
            </div>
            <!-- Hidden, not unmounted, once shown: replies being typed survive the toggle and the layout.
                 The band on top continues the PDF's bar, as the tab strip runs over the editor's margin. -->
            <div v-if="railMounted" v-show="railShown" class="relative flex min-h-0 min-w-52 shrink-0 flex-col" :style="marginWidthStyle()" data-testid="pdf-review-rail">
                <MarginResizeHandle />
                <div class="h-10 shrink-0 bg-tab-band" />
                <div class="flex min-h-0 flex-1 flex-col border-l border-border">
                    <ReviewMargin :file-id="null" :pdf="rail" />
                </div>
            </div>
        </div>
    </div>
</template>
