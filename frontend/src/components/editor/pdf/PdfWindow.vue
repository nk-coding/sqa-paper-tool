<script setup lang="ts">
/**
 * The manuscript PDF in a window of its own (docs/develop/pdf-window.md): only the viewer, its bar
 * (page, zoom, fit, search, download, the build state; at the right end "Show in the editor again")
 * and notices, filling the window. It follows new builds on its own (pdfWindowProject.ts) and keeps
 * zoom and scroll on a new build like the editor's pane. With an editor tab of the project open
 * (pdfWindowLink.ts) it shows that tab's mark (forward search, the selected review item, the draft
 * being written), a double-click opens the source there, and a selection offers the drafts the tab
 * makes. The review rail beside the PDF (ADR 5) stays in the editor.
 */
import { computed, onBeforeUnmount, ref, watch } from "vue";
import { useI18n } from "vue-i18n";
import { PanelLeft } from "@lucide/vue";
import PdfViewer from "@/components/pdf/PdfViewer.vue";
import type { PdfSelection } from "@/components/pdf/selection";
import { TooltipButton } from "@/components/ui/button";
import type { DraftKind } from "@/lib/annotations/store";
import { usePdfStore } from "@/stores/pdf";
import PdfBuildState from "./PdfBuildState.vue";
import PdfDraftActions from "./PdfDraftActions.vue";
import { PdfWindowLink } from "./pdfWindowLink";
import { usePdfWindowProject } from "./pdfWindowProject";
import { pdfPointOf, textAroundPoint } from "./textAtPoint";
import { writingRequest } from "@/lib/writing/http";
import { loadGuestName } from "@/lib/writing/prefs";
import { citeCardOf } from "../latex/citeCard";
import type { BibEntry } from "../latex/project";
import { useCiteHover } from "./citeHover";
import PdfCiteCard from "./PdfCiteCard.vue";

const props = defineProps<{ projectId: string; shareToken: string | null; openerId: string | null }>();
const { t } = useI18n();
const pdfStore = usePdfStore();
const kind = `project:${props.projectId}`;
const viewer = ref<InstanceType<typeof PdfViewer> | null>(null);
const notice = ref<string | null>(null);

function flash(key: string) {
    notice.value = t(key);
    window.setTimeout(() => (notice.value = null), 3000);
}

const link = new PdfWindowLink({
    projectId: props.projectId,
    openerId: props.openerId,
    page: () => pdfStore.currentPage[kind] ?? null,
    onReveal: (r) => pdfStore.openAt(kind, r.page, { rects: r.rects }),
    onNotice: flash,
});
const doc = usePdfWindowProject({ projectId: props.projectId, shareToken: props.shareToken, target: link.target });
void doc.start();
onBeforeUnmount(() => (link.dispose(), doc.dispose()));
watch(() => pdfStore.currentPage[kind], () => link.hello());

const title = computed(() => doc.project.value?.title ?? "");
const filename = computed(() => `${title.value || "output"}.pdf`);
const mark = computed(() => link.markFor(doc.shown.value?.number ?? null));
// The tab is named after the area and the project, like the shell's (no product name).
watch(title, (name) => (document.title = [t("editor.pdfWindow.tabTitle"), name].filter(Boolean).join(" · ")), { immediate: true });

/** Hovering a citation link shows the cited paper (citeHover.ts); the bibliography is read again for each build. */
let bib: Promise<BibEntry[]> | null = null;
watch(() => doc.shown.value?.number, () => (bib = null));
function loadBib(): Promise<BibEntry[]> {
    const auth = { shareToken: props.shareToken, guestName: loadGuestName() };
    bib ??= writingRequest<BibEntry[]>(`/projects/${props.projectId}/bib`, {}, auth).catch(() => ((bib = null), []));
    return bib;
}
const cite = useCiteHover({
    async entries(keys) {
        const list = await loadBib();
        return keys.map((k) => citeCardOf(k, list.find((b) => b.key === k)));
    },
    scale: () => viewer.value?.scale ?? 0,
});

function onDblClick(e: MouseEvent) {
    const point = pdfPointOf(e, viewer.value?.scale ?? 0);
    if (!point) return;
    const around = textAroundPoint(e.clientX, e.clientY);
    if (!link.inverse(point, around.before, around.after)) flash("editor.pdfWindow.noEditor");
}

function draftFrom(k: DraftKind, selection: () => PdfSelection | null, close: () => void) {
    const sel = selection();
    close();
    if (sel && link.draft(k, sel)) flash("editor.pdfWindow.draftInEditor");
}
</script>

<template>
    <div class="flex h-full min-h-0 flex-col p-1.5" data-testid="pdf-window">
        <div class="sheet relative flex min-h-0 flex-1 flex-col overflow-hidden" @dblclick="onDblClick">
            <PdfViewer v-if="doc.pdfUrl.value" ref="viewer" :kind="kind" :label="title" :url="doc.pdfUrl.value" :active="true" :filename="filename" :mark="mark" keep-view @link-hover="cite.onLinkHover">
                <template #toolbar-status>
                    <PdfBuildState :builds="doc.builds" :shown="doc.shown.value" />
                </template>
                <template #toolbar-actions>
                    <TooltipButton v-if="link.active.value" variant="ghost" size="icon-sm" :tooltip="t('editor.pdfWindow.backToEditor')" data-pdf-window-back @click="link.reattach()">
                        <PanelLeft class="size-4" />
                    </TooltipButton>
                </template>
                <template #selection-actions="{ selection, close }">
                    <PdfDraftActions :kinds="link.kinds.value" @pick="(k) => draftFrom(k, selection, close)" />
                </template>
            </PdfViewer>
            <template v-else>
                <div class="h-10 shrink-0 bg-tab-band" />
                <div class="flex flex-1 items-center justify-center p-6 text-center text-sm text-muted-foreground">
                    <template v-if="doc.error.value">{{ t("editor.pdfWindow.unavailable", { detail: doc.error.value }) }}</template>
                    <template v-else>{{ doc.builds.running.value ? t("editor.build.compiling") : t("editor.pdf.compileFirst") }}</template>
                </div>
            </template>
            <!-- No "Open in Literature" here: the window has no project shell to open it in. -->
            <PdfCiteCard :card="cite.card.value" :can-open="false" @enter="cite.cardEnter" @leave="cite.cardLeave" />
            <div class="pointer-events-none absolute top-12 right-3 flex items-center gap-2 text-xs">
                <span v-if="notice" class="rounded-full bg-popover px-2.5 py-1 text-muted-foreground shadow-sm ring-1 ring-border">{{ notice }}</span>
            </div>
        </div>
    </div>
</template>
