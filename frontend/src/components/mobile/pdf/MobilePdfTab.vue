<script setup lang="ts">
/**
 * The PDF tab, where a project opens on a phone (ADR 7 §3): the latest build's PDF across the width
 * (the same PdfViewer and marks as the desktop, useManuscriptPdf.ts), with its page indicator and find;
 * pinch zoom is anchored at the fingers (usePdfZoom). The top bar names the file and the build and
 * offers Compile to those who may edit.
 *
 * - Comments on (default) / off: the review items of the Review tab's filter are marked faintly over
 *   their passages; tapping one opens its sheet. A chip "N on this page" lists the current page's items.
 * - A text selection offers Comment · Claim · Suggest below it; the draft opens in the review sheet,
 *   anchored on the LaTeX source read from the server (readSource.ts).
 * - The focused item (from the Review tab, a notification, the chat) is marked; `?thread=` /
 *   `?suggestion=` / `?claim=` open their sheet here.
 */
import { TooltipHint } from "@/components/ui/tooltip";
import { computed, reactive, ref } from "vue";
import { useI18n } from "vue-i18n";
import { MessageSquare, MessageSquareOff, RefreshCw } from "@lucide/vue";
import PdfViewer from "@/components/pdf/PdfViewer.vue";
import PdfBuildState from "@/components/editor/pdf/PdfBuildState.vue";
import PdfDraftActions from "@/components/editor/pdf/PdfDraftActions.vue";
import { useManuscriptPdf } from "@/components/editor/pdf/useManuscriptPdf";
import { useSelectionDrafts } from "@/components/editor/pdf/useSelectionDrafts";
import { useAnnotations } from "@/components/editor/annotations/useAnnotations";
import { useReviewDeepLink } from "@/components/editor/annotations/useReviewDeepLink";
import { useSession } from "@/components/editor/shell/inject";
import { useProjectShell } from "@/components/layout/projectShell";
import { Sheet } from "@/components/ui/sheet";
import { relativeTime } from "@/lib/notifications/display";
import type { EditorLayout } from "@/lib/writing/prefs";
import MobileTopBar from "../MobileTopBar.vue";
import ReviewList from "../review/ReviewList.vue";
import { FILTER_KINDS, reviewTab } from "../review/reviewList";
import { documentEntries } from "@/lib/annotations/marginEntries";
import { serverSourceReader } from "./readSource";

/** Comments on/off, kept while switching tabs. */
const pdfTab = reactive({ comments: true });

const { t, locale } = useI18n();
const session = useSession();
const shell = useProjectShell();
const a = useAnnotations();
const { store } = a;
useReviewDeepLink((kind, id) => store.focusItem(kind, id, false));

const viewer = ref<InstanceType<typeof PdfViewer> | null>(null);
const notice = ref<string | null>(null);
const pageSheet = ref(false);
const kind = `project:${session.ctx.projectId}`;
const markLayout = ref<EditorLayout>("pdf");
const listed = computed(() => documentEntries(store, FILTER_KINDS[reviewTab.filter], !reviewTab.openOnly).placed);
const m = useManuscriptPdf({ session, markLayout, itemsShown: () => pdfTab.comments, listed: () => listed.value });
const drafts = useSelectionDrafts({ session: { ctx: session.ctx, openSource: serverSourceReader(session) }, syncTex: m.syncTex, positionsUrl: m.positionsUrl, macros: m.macros, flash });

const page = computed(() => viewer.value?.currentPage ?? 1);
const onPage = computed(() => (pdfTab.comments ? listed.value.filter((e) => m.places.value.get(e.key)?.page === page.value) : []));
const canCompile = computed(() => session.ctx.canEdit.value);
const running = computed(() => session.builds.running.value);
const subtitle = computed(() => {
    const b = m.shown.value;
    if (!b) return session.builds.target.value;
    return [b.main_path, t("mobile.top.build", { n: b.number }), relativeTime(b.finished_at ?? b.started_at, locale.value)].join(" · ");
});
const projects = { name: "projects" };

function flash(key: string) {
    notice.value = t(key);
    window.setTimeout(() => (notice.value = null), 3000);
}

function onItemClick(key: string) {
    const e = listed.value.find((x) => x.key === key);
    if (e) store.focusItem(e.kind, key, false);
}
</script>

<template>
    <div class="flex min-h-0 flex-1 flex-col" data-mobile-screen="pdf">
        <MobileTopBar :title="session.ctx.title.value" :subtitle="subtitle" :back="shell?.guest ? null : projects" :back-label="t('mobile.top.backToProjects')" :bell="!shell?.guest">
            <template #action>
                <TooltipHint v-if="canCompile" :text="running ? t('mobile.pdf.compiling') : t('mobile.pdf.compile')" side="bottom">
                    <button
                        type="button"
                        class="flex size-11 shrink-0 items-center justify-center rounded-md text-foreground/80 outline-none focus-visible:ring-3 focus-visible:ring-ring/50 disabled:opacity-60"
                        :aria-label="running ? t('mobile.pdf.compiling') : t('mobile.pdf.compile')"
                        :disabled="running"
                        data-mobile-compile
                        @click="session.compileShown()"
                    ><RefreshCw class="size-5" :class="running && 'animate-spin'" /></button>
                </TooltipHint>
            </template>
        </MobileTopBar>
        <div class="sheet relative mx-1.5 mb-1.5 flex min-h-0 flex-1 flex-col overflow-hidden" data-testid="mobile-pdf">
            <PdfViewer
                v-if="m.pdfUrl.value"
                ref="viewer"
                :kind="kind"
                :label="session.ctx.title.value"
                :url="m.pdfUrl.value"
                :active="true"
                :filename="m.filename.value"
                :mark="m.reviewMark.value"
                :items="m.itemMarks.value"
                keep-view
                touch
                @item-click="onItemClick"
            >
                <template #toolbar-status>
                    <PdfBuildState :builds="session.builds" :shown="m.shown.value" />
                </template>
                <template #toolbar-actions>
                    <TooltipHint :text="pdfTab.comments ? t('mobile.pdf.commentsOn') : t('mobile.pdf.commentsOff')" side="bottom">
                        <button
                            type="button"
                            class="flex size-11 shrink-0 items-center justify-center rounded-md outline-none focus-visible:ring-3 focus-visible:ring-ring/50"
                            :class="pdfTab.comments ? 'text-foreground' : 'text-muted-foreground'"
                            :aria-label="t('mobile.pdf.commentsOn')"
                            :aria-pressed="pdfTab.comments"
                            data-mobile-comments
                            @click="pdfTab.comments = !pdfTab.comments"
                        >
                            <MessageSquare v-if="pdfTab.comments" class="size-5" /><MessageSquareOff v-else class="size-5" />
                        </button>
                    </TooltipHint>
                </template>
                <template #selection-actions="{ selection, close }">
                    <PdfDraftActions :kinds="drafts.kinds.value" @pick="(k) => drafts.fromSelection(k, selection, close)" />
                </template>
            </PdfViewer>
            <p v-else class="flex flex-1 items-center justify-center p-6 text-center text-sm text-muted-foreground">
                {{ running ? t("editor.build.compiling") : t("mobile.pdf.none") }}
            </p>
            <button
                v-if="onPage.length"
                type="button"
                class="absolute right-4 bottom-4 z-(--z-raised) flex h-11 items-center gap-2 rounded-full bg-popover px-4 text-sm font-medium shadow-md ring-1 ring-border"
                data-mobile-on-page
                @click="pageSheet = true"
            >
                <MessageSquare class="size-4" aria-hidden="true" />{{ t("mobile.pdf.onPage", { n: onPage.length }, onPage.length) }}
            </button>
            <p v-if="notice" class="pointer-events-none absolute inset-x-4 top-14 rounded-md bg-popover px-3 py-2 text-center text-xs text-muted-foreground shadow-sm ring-1 ring-border" role="status">{{ notice }}</p>
        </div>
        <Sheet v-model:open="pageSheet" :title="t('mobile.pdf.onPageTitle', { page })">
            <ReviewList :rows="onPage" :path-of="a.pathOf" @opened="pageSheet = false" />
        </Sheet>
    </div>
</template>
