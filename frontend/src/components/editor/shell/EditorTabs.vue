<script setup lang="ts">
/**
 * The tab strip of the open files, on the source pane's header band: the app's floating pills
 * (ui/tabs/pill.ts), the active one a pill in the sheet's colour that does not touch the editor
 * below; inactive tabs muted text. Icon by file type; close button on hover (always on the active
 * tab), middle click or Delete closes, arrows/Home/End move between tabs, drag to reorder, the
 * wheel scrolls an overflowing strip. Actions of the active file sit at the right end: symbol
 * palette (LaTeX), show in PDF, review margin.
 */
import { computed, nextTick, ref, watch } from "vue";
import { useI18n } from "vue-i18n";
import { BookMarked, File, FileCode, FileImage, FileText, Lock, ScanSearch, Shapes, Workflow, X } from "@lucide/vue";
import { TooltipButton } from "@/components/ui/button";
import { TooltipHint } from "@/components/ui/tooltip";
import { TAB_PILL, TAB_STRIP, tabKeyTarget } from "@/components/ui/tabs";
import { cn } from "@/lib/utils";
import SymbolPalette from "@/components/editor/latex/SymbolPalette.vue";
import { ReviewToggle } from "@/components/editor/annotations";
import { isDrawioPath } from "@/lib/diagrams/drawio";
import { isHylimoPath } from "@/lib/hylimo/diagrams";
import { baseName, extension, isLatexFile, previewKind } from "@/lib/writing/tree";
import type { EditorFile } from "@/lib/writing/types";
import { useSession } from "./inject";

const { t } = useI18n();
const session = useSession();
const { tabs } = session;
const strip = ref<HTMLElement | null>(null);

const openFiles = computed(() =>
    tabs.openIds.value.map((id) => session.files.value.find((f) => f.id === id)).filter((f): f is EditorFile => !!f),
);
const active = computed(() => openFiles.value.find((f) => f.id === tabs.activeFileId.value) ?? null);
const activeIsText = computed(() => !!active.value && active.value.kind === "text" && previewKind(active.value) === "none");

/** Icon and tint per file type (tints are the app's accents, kept faint). */
function iconOf(f: EditorFile): { icon: unknown; tint: string } {
    const kind = previewKind(f);
    if (kind === "image") return { icon: FileImage, tint: "text-house-in" };
    if (kind === "pdf") return { icon: FileText, tint: "text-destructive/80" };
    if (extension(f.path) === "bib") return { icon: BookMarked, tint: "text-accent-amber" };
    if (isLatexFile(f.path)) return { icon: FileCode, tint: "text-accent-blue" };
    if (isHylimoPath(f.path)) return { icon: Shapes, tint: "text-house-in" };
    if (isDrawioPath(f.path)) return { icon: Workflow, tint: "text-house-in" };
    return { icon: f.kind === "text" ? FileText : File, tint: "text-muted-foreground" };
}

const TAB_MIME = "application/x-sqa-editor-tab";
const dragOver = ref<string | null>(null);

function onDragStart(e: DragEvent, id: string) {
    e.dataTransfer?.setData(TAB_MIME, id);
    if (e.dataTransfer) e.dataTransfer.effectAllowed = "move";
}

function onDrop(e: DragEvent, targetId: string) {
    dragOver.value = null;
    const id = e.dataTransfer?.getData(TAB_MIME);
    if (id && id !== targetId) tabs.move(id, tabs.openIds.value.indexOf(targetId));
}

function onAuxClick(e: MouseEvent, id: string) {
    if (e.button === 1) tabs.close(id);
}

/** Arrows/Home/End activate and focus a neighbour; Delete closes the focused tab. */
async function onKeydown(e: KeyboardEvent, id: string) {
    const ids = tabs.openIds.value;
    if (e.key === "Delete") {
        e.preventDefault();
        tabs.close(id);
    } else {
        const to = tabKeyTarget(e.key, ids.indexOf(id), ids.length);
        if (to === null) return;
        e.preventDefault();
        tabs.activeFileId.value = ids[to]!;
    }
    await nextTick();
    strip.value?.querySelector<HTMLElement>(`[data-tab-id="${tabs.activeFileId.value}"]`)?.focus();
}

/** A vertical wheel scrolls the strip sideways. */
function onWheel(e: WheelEvent) {
    if (!strip.value || Math.abs(e.deltaY) <= Math.abs(e.deltaX)) return;
    strip.value.scrollLeft += e.deltaY;
}

watch(() => tabs.activeFileId.value, async (id) => {
    await nextTick();
    strip.value?.querySelector<HTMLElement>(`[data-tab-id="${id}"]`)?.scrollIntoView({ block: "nearest", inline: "nearest" });
});

function showActiveInPdf() {
    const editor = session.ctx.getEditor();
    const pos = editor?.getPosition();
    if (active.value && pos) session.ctx.revealInPdf(active.value.path, pos.lineNumber, pos.column - 1);
}
</script>

<template>
    <div class="flex h-10 shrink-0 items-center bg-tab-band" data-testid="editor-tabs">
        <div
            ref="strip"
            :class="cn(TAB_STRIP, 'scrollbar-none flex h-full w-auto min-w-0 flex-1 overflow-x-auto px-1.5')"
            role="tablist"
            :aria-label="t('editor.tabs.label')"
            @wheel.passive="onWheel"
        >
            <div
                v-for="f in openFiles"
                :key="f.id"
                role="tab"
                :data-tab-id="f.id"
                :data-state="f.id === tabs.activeFileId.value ? 'active' : 'inactive'"
                :aria-selected="f.id === tabs.activeFileId.value"
                :tabindex="f.id === tabs.activeFileId.value ? 0 : -1"
                aria-keyshortcuts="Delete"
                draggable="true"
                :class="cn(TAB_PILL, 'group max-w-56 cursor-pointer scroll-mx-1.5 pr-1 pl-2', dragOver === f.id && 'ring-1 ring-ring ring-inset')"
                @click="tabs.activeFileId.value = f.id"
                @keydown="onKeydown($event, f.id)"
                @auxclick="onAuxClick($event, f.id)"
                @mousedown.middle.prevent
                @dragstart="onDragStart($event, f.id)"
                @dragover.prevent="dragOver = f.id"
                @dragleave="dragOver = null"
                @drop.prevent="onDrop($event, f.id)"
            >
                <component :is="iconOf(f).icon" class="size-4 shrink-0" :class="iconOf(f).tint" />
                <TooltipHint :text="f.path" side="bottom">
                    <span class="truncate">{{ baseName(f.path) }}</span>
                </TooltipHint>
                <Lock v-if="f.generated" class="size-3 shrink-0 opacity-70" :aria-label="t('editor.tree.generated')" />
                <button
                    type="button"
                    tabindex="-1"
                    class="flex size-5 shrink-0 items-center justify-center rounded hover:bg-muted-foreground/20"
                    :class="f.id === tabs.activeFileId.value ? 'opacity-70 hover:opacity-100' : 'opacity-0 group-hover:opacity-70 hover:!opacity-100'"
                    :aria-label="t('editor.tabs.close')"
                    @click.stop="tabs.close(f.id)"
                >
                    <X class="size-3.5" />
                </button>
            </div>
        </div>
        <div v-if="activeIsText" class="flex h-full shrink-0 items-center gap-0.5 px-1.5">
            <SymbolPalette v-if="isLatexFile(active!.path)" :file-id="active!.id" />
            <TooltipButton variant="ghost" size="icon-sm" side="bottom" :tooltip="t('editor.pdf.showInPdfKey')" @click="showActiveInPdf">
                <ScanSearch class="size-4" />
            </TooltipButton>
            <ReviewToggle v-if="session.layout.value !== 'pdf'" />
        </div>
    </div>
</template>
