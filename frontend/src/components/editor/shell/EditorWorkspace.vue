<script setup lang="ts">
/**
 * The manuscript in the project shell's main area: editor toolbar, then Source (with the review
 * margin) | PDF, resizable and remembered per project. Source and PDF have no default size: reka
 * keeps a panel's default from its mount, so they share the width. The files, search, history
 * and share panels are the shell's side panel (ProjectShellView), not columns of this view.
 *
 * Stays mounted while the shell shows another section (`active` false) so open documents live on.
 * Switching the layout never unmounts the source or the PDF either (that would drop every Monaco
 * editor — undo, cursor, folding, the outline — or the PDF's zoom and scroll): both panels stay
 * and the hidden one is collapsed to 0, `expand()` brings back its previous size. Dragging a
 * panel shut switches the layout the same way. While the PDF is open in a window of its own
 * (`shownLayout` is then *Source*) the PDF panel stays collapsed and the chosen layout is kept for
 * its return.
 */
import { onMounted, ref, watch } from "vue";
import { useI18n } from "vue-i18n";
import { useEventListener } from "@vueuse/core";
import { ResizableHandle, ResizablePanel, ResizablePanelGroup } from "@/components/ui/resizable";
import { splitterSaveId } from "@/lib/writing/prefs";
import PdfPane from "../pdf/PdfPane.vue";
import EditorArea from "./EditorArea.vue";
import EditorToolbar from "./EditorToolbar.vue";
import GitConflictBanner from "./GitConflictBanner.vue";
import type { EditorLayout } from "@/lib/writing/prefs";
import type { PanelApi } from "./collapsible";
import { useSession } from "./inject";
import { useReviewDeepLink } from "../annotations/useReviewDeepLink";
import DraftPopover from "../annotations/panel/DraftPopover.vue";

const props = defineProps<{ active: boolean }>();
const { t } = useI18n();
const s = useSession();
useReviewDeepLink(); // ?thread= / ?suggestion= / ?claim= from notifications

type Panel = PanelApi;
const source = ref<Panel | null>(null);
const pdf = ref<Panel | null>(null);
/** Set while the layout is being applied: the collapse/expand events it causes are ours. */
let applying = true;

function apply(layout: EditorLayout) {
    const src = source.value, out = pdf.value;
    if (!src || !out) return;
    applying = true;
    // Expand first: collapsing the only expanded panel would leave nothing.
    if (layout !== "pdf" && src.isCollapsed) src.expand();
    if (layout !== "source" && out.isCollapsed) out.expand();
    if (layout === "pdf" && !src.isCollapsed) src.collapse();
    if (layout === "source" && !out.isCollapsed) out.collapse();
    requestAnimationFrame(() => (applying = false));
}

/** A panel dragged shut (or open again) switches the layout. */
function synced() {
    if (applying || !source.value || !pdf.value || s.pdfWindow.detached.value) return;
    const srcOpen = !source.value.isCollapsed, pdfOpen = !pdf.value.isCollapsed;
    s.layout.value = srcOpen && pdfOpen ? "both" : srcOpen ? "source" : "pdf";
}

// The panel group lays its panels out after mounting: apply the layout from the next frame on.
onMounted(() => requestAnimationFrame(() => {
    apply(s.shownLayout.value);
    watch(s.shownLayout, apply);
}));

// Ctrl/Cmd+S and Ctrl/Cmd+Enter compile from anywhere (the editor handles its own first).
useEventListener(window, "keydown", (e: KeyboardEvent) => {
    if (!props.active || e.defaultPrevented || !(e.ctrlKey || e.metaKey) || e.altKey || e.shiftKey) return;
    if (e.key !== "s" && e.key !== "Enter") return;
    e.preventDefault();
    void s.ctx.compile();
});
</script>

<template>
    <div class="flex min-h-0 w-full flex-1 flex-col" :aria-label="t('editor.main')" role="region">
        <EditorToolbar />
        <GitConflictBanner />
        <p v-if="s.error.value" class="px-3 pb-1 text-xs text-destructive">{{ s.error.value }}</p>
        <ResizablePanelGroup direction="horizontal" :auto-save-id="splitterSaveId(s.ctx.projectId, 'main')" class="min-h-0 flex-1 gap-0">
            <ResizablePanel
                id="source"
                ref="source"
                :order="1"
                :min-size="25"
                collapsible
                :collapsed-size="0"
                class="sheet flex min-h-0 flex-col overflow-hidden data-[state=collapsed]:invisible"
                data-testid="source-panel"
                @collapse="synced"
                @expand="synced"
            >
                <EditorArea />
            </ResizablePanel>
            <ResizableHandle v-show="s.shownLayout.value === 'both'" gap :disabled="s.shownLayout.value !== 'both'" />
            <ResizablePanel
                id="pdf"
                ref="pdf"
                :order="2"
                :min-size="18"
                collapsible
                :collapsed-size="0"
                class="sheet flex min-h-0 flex-col overflow-hidden data-[state=collapsed]:invisible"
                data-testid="pdf-panel"
                @collapse="synced"
                @expand="synced"
            >
                <PdfPane />
            </ResizablePanel>
        </ResizablePanelGroup>
        <DraftPopover />
    </div>
</template>
