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
 * One top bar only: the viewer's own controls (page, zoom, fit, search, download), on the header
 * band and as high as the editor's tab strip; a running build (spinner) and a newer build than the
 * one shown (its status pill) sit at the bar's left end. Notices float over the page area.
 */
import { computed, ref, shallowRef, watch } from "vue";
import { useI18n } from "vue-i18n";
import { LoaderCircle } from "@lucide/vue";
import PdfViewer from "@/components/pdf/PdfViewer.vue";
import { forwardSearch, inverseSearch, loadSyncTex } from "@/lib/synctex";
import { loadPositions } from "@/lib/positions/load";
import type { Build } from "@/lib/writing/types";
import { useAnnotationsStore } from "@/lib/annotations/store";
import { usePdfStore } from "@/stores/pdf";
import { useSession } from "../shell/inject";
import BuildStatusPill from "../shell/BuildStatusPill.vue";
import type { PdfMark } from "@/components/pdf/mark";
import { cursorLineTarget, markOf, useReviewMark } from "./reviewMark";
import { pdfPointOf, textAroundPoint } from "./textAtPoint";
import { useSelectionDrafts } from "./useSelectionDrafts";
import KindIcon from "../annotations/margin/KindIcon.vue";
import { Button } from "@/components/ui/button";
import type { PdfSelection } from "@/components/pdf/selection";
import type { DraftKind } from "@/lib/annotations/store";

const { t } = useI18n();
const session = useSession();
const pdfStore = usePdfStore();
const viewer = ref<InstanceType<typeof PdfViewer> | null>(null);
const notice = ref<string | null>(null);

const kind = `project:${session.ctx.projectId}`;
/** The build whose PDF is shown: the latest one that has a PDF (also while a newer one runs or failed). */
const shown = shallowRef<Build | null>(null);
watch(
    () => session.builds.pdfBuild.value,
    (b) => {
        if (b?.pdf_url) shown.value = b;
    },
    { immediate: true },
);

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
const textOf = (fileId: string) => session.ctx.getYText(fileId)?.toString() ?? null;
const reviewMark = useReviewMark({ source: annotations, layout: session.layout, synctexUrl, positionsUrl, textOf });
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

function flash(key: string) {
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
            if (pos) pdfStore.openAt(kind, pos.page, { rects: [pos.rect] });
            else flash("editor.pdf.notFound");
        } catch {
            flash("editor.pdf.noSynctex");
        }
    },
);

const drafts = useSelectionDrafts({ session, syncTex, positionsUrl, flash });
const KIND_ICON = { comment: "thread", claim: "claim", suggest: "suggestion" } as const;

function draftFrom(kind: DraftKind, selection: () => PdfSelection | null, close: () => void) {
    const sel = selection();
    close();
    if (sel) void drafts.start(kind, sel);
}

async function onDblClick(e: MouseEvent) {
    const point = pdfPointOf(e, viewer.value?.scale ?? 0);
    if (!point) return;
    const around = textAroundPoint(e.clientX, e.clientY);
    try {
        const src = inverseSearch(await syncTex(), point.page, point.x, point.y);
        if (src) await session.revealFromPdf(src.input, src.line, around.before, around.after);
        else flash("editor.pdf.notFound");
    } catch {
        flash("editor.pdf.noSynctex");
    }
}
</script>

<template>
    <div class="relative flex h-full min-h-0 flex-col" data-testid="pdf-pane">
        <div v-if="!pdfUrl" class="h-10 shrink-0 bg-tab-band" />
        <div class="flex min-h-0 flex-1 flex-col" @dblclick="onDblClick">
            <PdfViewer v-if="pdfUrl" ref="viewer" :kind="kind" :label="session.ctx.title.value" :url="pdfUrl" :active="true" :filename="filename" :mark="mark" keep-view>
                <template #toolbar-status>
                    <LoaderCircle v-if="session.builds.running.value" class="size-4 shrink-0 animate-spin text-muted-foreground" data-pdf-build-running />
                    <span v-if="session.builds.lastBuild.value && session.builds.lastBuild.value !== shown" class="min-w-0 shrink-0">
                        <BuildStatusPill />
                    </span>
                </template>
                <template #selection-actions="{ selection, close }">
                    <Button v-for="k in drafts.kinds.value" :key="k" size="xs" variant="ghost" :data-pdf-draft="k" @click="draftFrom(k, selection, close)">
                        <KindIcon :kind="KIND_ICON[k]" />
                        {{ t(`annotations.menu.${k}`) }}
                    </Button>
                </template>
            </PdfViewer>
            <div v-else class="flex flex-1 items-center justify-center p-6 text-center text-sm text-muted-foreground">
                {{ session.builds.running.value ? t("editor.build.compiling") : t("editor.pdf.compileFirst") }}
            </div>
        </div>
        <div class="pointer-events-none absolute top-12 right-3 flex items-center gap-2 text-xs">
            <span v-if="notice" class="rounded-full bg-popover px-2.5 py-1 text-muted-foreground shadow-sm ring-1 ring-border">{{ notice }}</span>
        </div>
    </div>
</template>
