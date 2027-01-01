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
 * While the rail's Review panel is open (ADR 11), in every layout, every listed item's passage is
 * marked faintly in the PDF: hovering one marks its row and shows a comment or suggestion in a card (itemHover.ts), clicking it opens the row. The items the PDF
 * places are handed to the panel (`pdfShows`), which pins the others in the PDF layout, and so is the
viewer's geometry (`pdfRail`), which the PDF layout's cards line up with (ADR 11 §2a). A selection's
 * comment or suggestion is written in a popover at the selection, a claim in the panel, the source
 * opened in the background (useSelectionDrafts). Items of files that are not open are marked and placed from the server's
 * text (useDocumentTexts).
 *
 * One top bar only: the viewer's own controls (page, zoom, fit, search, download), on the header
 * band and as high as the editor's tab strip; a running build (spinner) and a newer build than the
 * one shown (its status pill) sit at the bar's left end, "Open in a separate window" at its right end.
 * Notices float over the page area.
 *
 * With the PDF in its own window (pdfWindowEditor.ts, docs/develop/pdf-window.md) the pane is
 * collapsed and has no viewer, but keeps working for the window: forward search, the review mark,
 * double-clicks and selection drafts there go through it (pdfWindowBridge.ts), its notices go there.
 *
 * "With suggestions" (members, while suggestions are pending) shows the preview PDF instead
 * (useSuggestionPreview.ts, docs/develop/track-changes.md): its changes are marked whether the Review
 * panel is open or not, a click opens the suggestion there, jumps are translated between the preview's
 * lines and the live text's, and nothing is drafted on it.
 */
import { computed, nextTick, onBeforeUnmount, ref, shallowRef, watch } from "vue";
import { useI18n } from "vue-i18n";
import { useElementSize } from "@vueuse/core";
import { FileText, GitPullRequestArrow, PictureInPicture2 } from "@lucide/vue";
import PdfViewer from "@/components/pdf/PdfViewer.vue";
import { forwardSearch, inverseSearch } from "@/lib/synctex";
import { loadPositions } from "@/lib/positions/load";
import type { AnnotKind } from "@/lib/annotations/ranges";
import type { EditorLayout } from "@/lib/writing/prefs";
import { useAnnotationsStore } from "@/lib/annotations/store";
import { usePdfStore } from "@/stores/pdf";
import { useSession } from "../shell/inject";
import PdfBuildState from "./PdfBuildState.vue";
import { bridgePdfWindow } from "./pdfWindowBridge";
import type { PdfMark } from "@/components/pdf/mark";
import { cursorLineTarget, markOf } from "./reviewMark";
import { pdfPointOf, textAroundPoint } from "./textAtPoint";
import { useSelectionDrafts } from "./useSelectionDrafts";
import { useManuscriptPdf } from "./useManuscriptPdf";
import { hoveredItem } from "../annotations/editor/hover";
import { documentEntries } from "@/lib/annotations/marginEntries";
import { reviewMargin } from "@/lib/annotations/margin";
import { pdfShows } from "@/lib/annotations/reviewPanel";
import { pdfRail, type PdfRail } from "../annotations/margin/geometry";
import { liveLine, previewLine } from "@/lib/suggestionPreview";
import Segmented from "../shell/Segmented.vue";
import PdfPreviewBar from "./PdfPreviewBar.vue";
import { useSuggestionPreview } from "./useSuggestionPreview";
import { usePreviewView } from "./usePreviewView";
import PdfDraftActions from "./PdfDraftActions.vue";
import { rectDraftAnchor } from "../annotations/editor/draftAnchor";
import { TooltipButton } from "@/components/ui/button";
import type { PagePoint } from "@/components/pdf/selection";
import { useProjectCiteHover } from "./projectCiteHover";
import PdfCiteCard from "./PdfCiteCard.vue";
import { useItemHover } from "./itemHover";
import PdfItemCard from "./PdfItemCard.vue";
import { guestRights, rightsOf } from "@/lib/annotations/roles";

const { t } = useI18n();
const session = useSession();
const pdfStore = usePdfStore();
const viewer = ref<InstanceType<typeof PdfViewer> | null>(null);
const notice = ref<string | null>(null);

const kind = `project:${session.ctx.projectId}`;
const pdfWindow = session.pdfWindow;
const detached = pdfWindow.detached;
/** The marks follow the layout; the PDF window shows the PDF whatever the layout here is. */
const markLayout = computed<EditorLayout>(() => (detached.value ? "both" : session.layout.value));

const annotations = useAnnotationsStore();
/** The Review panel is open: the PDF marks its items faintly and places them for it (any layout with the PDF here). */
const itemsShown = computed(() => !detached.value && reviewMargin.open);
/** The panel's items (its kind, resolved and group filters), each marked faintly over its passage: hover marks the row, a click opens it. */
const listedItems = computed(() => documentEntries(annotations, reviewMargin.filter, reviewMargin.showResolved, reviewMargin.group).placed);
/** The PDF as if the pending suggestions were accepted; never for a share link, never in the PDF window. */
const preview = useSuggestionPreview({
    make: (target) => session.api.suggestionPreview(target),
    target: session.builds.target,
    build: () => (session.builds.running.value ? null : (session.builds.lastBuild.value?.number ?? null)),
    suggestions: () => annotations.pending,
});
const previewOffered = computed(() => !session.ctx.shareToken && (preview.on.value || annotations.pending.length > 0));
watch(detached, (away) => away && (preview.on.value = false));
const version = computed({ get: () => (preview.on.value ? "preview" : "current"), set: (v) => (preview.on.value = v === "preview") });
/** The pane's width (px) from which the switch's names fit beside the bar's centred controls. */
const VERSION_LABELS_FROM = 820;
const pane = ref<HTMLElement | null>(null);
const { width: paneWidth } = useElementSize(pane);
const versions = computed(() => [
    { value: "current", label: t("editor.preview.current"), icon: FileText },
    { value: "preview", label: t("editor.preview.withSuggestions"), icon: GitPullRequestArrow },
]);
/** The preview's changes are marked, with the Review panel closed too. */
const changesMarked = computed(() => !!preview.shown.value && preview.marks.value);
/** The items marked in the PDF: the panel's, and the preview's changes. */
const markedItems = computed(() => {
    const ids = new Set(changesMarked.value ? preview.shown.value!.changes.map((c) => c.id) : []);
    const panel = itemsShown.value ? listedItems.value : [];
    const more = documentEntries(annotations, ["suggestion"], false).placed.filter((e) => ids.has(e.key) && !panel.some((x) => x.key === e.key));
    return [...panel, ...more];
});
const m = useManuscriptPdf({
    session, markLayout, itemsShown: () => itemsShown.value || changesMarked.value, listed: () => markedItems.value,
    preview: usePreviewView(preview.shown, annotations, () => preview.marks.value),
});
/** Applied suggestions still pending that carry no mark (null: where they are is still being looked up). */
const unmarked = computed(() => {
    if (!changesMarked.value || !m.sources.positions.value || !m.sources.sync.value) return null;
    const marked = new Set(itemMarks.value.map((i) => i.key));
    return preview.shown.value!.changes.filter((c) => !marked.has(c.id) && annotations.pending.some((s) => s.id === c.id)).map((c) => c.id);
});
/** How the preview's bar lists a suggestion: what it writes, or what it deletes. */
function suggestionName(id: string): string {
    const s = annotations.suggestions.find((x) => x.id === id);
    return s ? s.replacement.trim() || s.anchor.quote : id;
}
const { shown, pdfUrl, positionsUrl, filename, syncTex, textOf, macros, reviewMark, itemMarks } = m;
/** What the PDF places, for the panel's "not in the PDF" group (nothing known before anything is placed). */
watch([() => m.places.value, itemsShown], ([places, on]) => (pdfShows.value = on && places.size ? new Set(places.keys()) : null), { immediate: true });
/** The *PDF* layout's Review panel lines its cards up with this PDF (margin/geometry.ts). */
const rail: PdfRail = { viewer: computed(() => viewer.value?.geometry ?? null), places: m.places };
watch(itemsShown, (on) => (pdfRail.value = on ? rail : null), { immediate: true });
onBeforeUnmount(() => {
    pdfShows.value = null;
    if (pdfRail.value === rail) pdfRail.value = null;
});
/** Drafts from a PDF selection open in the Review panel, the source in the background (the layout stays). */
const drafts = useSelectionDrafts({ session, syncTex, positionsUrl, macros, flash, background: true, anchor: selectionAnchor });
/** The PDF's text selection on screen, for a comment's or suggestion's popover (null: nothing selected). */
function selectionAnchor() {
    const sel = window.getSelection();
    const rect = sel && sel.rangeCount ? sel.getRangeAt(0).getBoundingClientRect() : null;
    return rect && rect.width ? rectDraftAnchor(rect) : null;
}

/** Pointing at a comment's or suggestion's mark shows it in a card (itemHover.ts), like a citation's paper. */
const itemCard = useItemHover(annotations);
const canResolve = computed(() => guestRights(rightsOf(session.ctx.role.value), !!session.ctx.shareToken).comment);

function onItemHover(key: string | null, box: DOMRect | null) {
    hoveredItem.value = key;
    itemCard.onItemHover(key, box);
}

/** Open an item in the Review panel. The panel opens the file of an item focused while it is there
 *  (useReviewPanel.ts), so a closed one is opened first. */
async function openInReview(kind: AnnotKind, id: string) {
    if (!reviewMargin.open) {
        await reviewMargin.setOpen(true);
        await nextTick();
    }
    annotations.focusItem(kind, id, false);
}

/** The card's "Show in the Review panel". */
function openItemCard() {
    const c = itemCard.card.value;
    itemCard.dismiss();
    if (c) void openInReview(c.kind, c.kind === "thread" ? c.thread.id : c.suggestion.id);
}

async function resolveFromCard(id: string) {
    itemCard.dismiss();
    await annotations.api().threads.resolve(id).then(() => annotations.reload("threads")).catch(() => undefined);
}

function onItemClick(key: string) {
    itemCard.dismiss();
    const e = markedItems.value.find((x) => x.key === key);
    if (e) void openInReview(e.kind, key);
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

/** The live text of a file, for translating lines to and from the preview's. */
function liveText(path: string): string | null {
    const file = session.ctx.files.value.find((f) => f.path === path);
    return file ? m.liveTextOf(file.id) : null;
}
function lineInPdf(path: string, line: number): number {
    const text = preview.shown.value && liveText(path);
    return text ? previewLine(preview.shown.value!, path, line, text) : line;
}
function lineInSource(path: string, line: number): number {
    const text = preview.shown.value && liveText(path);
    return text ? liveLine(preview.shown.value!, path, line, text) : line;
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
            const line = lineInPdf(req.path, req.line);
            const marked = await lineMark(sync, req.path, line, -req.nonce); // own nonce range: never equals a margin item's
            if (marked) {
                cursorMark.value = marked;
                return;
            }
            const pos = forwardSearch(sync, req.path, line);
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

function onDblClick(e: MouseEvent) {
    const point = pdfPointOf(e, viewer.value?.scale ?? 0);
    if (point) void inverseAt(point, textAroundPoint(e.clientX, e.clientY));
}

/** Inverse search from a point on a page (here or in the PDF window), refined by the text around it. */
async function inverseAt(point: PagePoint, around: { before: string; after: string }) {
    try {
        const src = inverseSearch(await syncTex(), point.page, point.x, point.y);
        if (src) await session.revealFromPdf(src.input, lineInSource(src.input, src.line), around.before, around.after);
        else flash("editor.pdf.notFound");
    } catch {
        flash("editor.pdf.noSynctex");
    }
}

/** Hovering a citation shows the cited paper (projectCiteHover.ts); without hyperref's links SyncTeX finds the \cite. */
const cite = useProjectCiteHover({ session: () => session, syncTex: () => (preview.shown.value ? Promise.reject(new Error("preview lines")) : syncTex()), scale: () => viewer.value?.scale ?? 0 });

bridgePdfWindow({
    link: pdfWindow, mark, shown, kinds: drafts.kinds, inverse: inverseAt,
    draft: (k, sel) => drafts.start(k, sel),
    reopenAt: (page) => pdfStore.openAt(kind, page),
});
</script>

<template>
    <div ref="pane" class="flex h-full min-h-0 flex-col" data-testid="pdf-pane">
        <div v-if="!pdfUrl" class="h-10 shrink-0 bg-tab-band" />
        <div class="flex min-h-0 flex-1">
            <div class="relative flex min-h-0 min-w-0 flex-1 flex-col" @dblclick="onDblClick" @pointermove="cite.onPointerMove" @pointerleave="cite.onPointerLeave">
                <PdfViewer v-if="pdfUrl && !detached" ref="viewer" :kind="kind" :label="session.ctx.title.value" :url="pdfUrl" :active="true" :filename="filename" :mark="mark" :items="itemMarks" keep-view @item-hover="onItemHover" @item-click="onItemClick" @link-hover="cite.onLinkHover">
                    <template #toolbar-status>
                        <Segmented v-if="previewOffered" v-model="version" :options="versions" :label="t('editor.preview.label')" size="row" :icon-only="paneWidth < VERSION_LABELS_FROM" data-pdf-version />
                        <PdfBuildState :builds="session.builds" :shown="shown" :on-open-problems="() => (session.problemsOpen.value = true)" />
                    </template>
                    <template #toolbar-actions>
                        <TooltipButton v-if="pdfWindow.supported" variant="ghost" size="icon-sm" :tooltip="t('editor.pdfWindow.open')" data-pdf-window-open @click="openWindow">
                            <PictureInPicture2 class="size-4" />
                        </TooltipButton>
                    </template>
                    <template #below-toolbar>
                        <PdfPreviewBar v-if="preview.on.value" v-model:marks="preview.marks.value" :latest="preview.latest.value" :loading="preview.loading.value" :error="preview.error.value" :unmarked="unmarked" :name-of="suggestionName" @open="(id) => openInReview('suggestion', id)" />
                    </template>
                    <template #selection-actions="{ selection, close }">
                        <PdfDraftActions v-if="!preview.shown.value" :kinds="drafts.kinds.value" @pick="(k) => drafts.fromSelection(k, selection, close)" />
                    </template>
                </PdfViewer>
                <div v-else-if="!detached" class="flex flex-1 items-center justify-center p-6 text-center text-sm text-muted-foreground">
                    {{ session.builds.running.value ? t("editor.build.compiling") : t("editor.pdf.compileFirst") }}
                </div>
                <PdfCiteCard :card="cite.card.value" :can-open="true" @open="cite.open" @enter="cite.cardEnter" @leave="cite.cardLeave" />
                <!-- A citation inside a commented passage shows its paper: one card at a time. -->
                <PdfItemCard :card="cite.card.value ? null : itemCard.card.value" :can-resolve="canResolve" @open="openItemCard" @resolve="resolveFromCard" @enter="itemCard.cardEnter" @leave="itemCard.cardLeave" />
                <div class="pointer-events-none absolute top-12 right-3 flex items-center gap-2 text-xs">
                    <span v-if="notice" class="rounded-full bg-popover px-2.5 py-1 text-muted-foreground shadow-sm ring-1 ring-border">{{ notice }}</span>
                </div>
            </div>
        </div>
    </div>
</template>
