<script setup lang="ts">
/**
 * The source column: tab strip, one editor (or preview, the HyLiMo hybrid editor for a `.hyl`
 * diagram or the draw.io editor for a `.drawio` one, both loaded on demand) per open file — kept mounted
 * so switching tabs keeps the live document — the review margin beside the editor
 * (toggled from the editor toolbar, resized at its left edge) and the collapsible Problems panel.
 */
import { computed, defineAsyncComponent, ref, watch } from "vue";
import { useI18n } from "vue-i18n";
import { ResizableHandle, ResizablePanel, ResizablePanelGroup } from "@/components/ui/resizable";
import { reviewMargin } from "@/lib/annotations/margin";
import { marginWidthStyle } from "@/lib/annotations/marginWidth";
import { diagnosticsFor } from "@/lib/writing/diagnostics";
import { splitterSaveId } from "@/lib/writing/prefs";
import { isDrawioPath } from "@/lib/diagrams/drawio";
import { isHylimoPath } from "@/lib/hylimo/diagrams";
import { previewKind } from "@/lib/writing/tree";
import type { Diagnostic, EditorFile } from "@/lib/writing/types";
import CodeEditor from "../CodeEditor.vue";
import FilePreview from "../FilePreview.vue";
import ReviewMargin from "../annotations/ReviewMargin.vue";
import MarginResizeHandle from "../annotations/margin/MarginResizeHandle.vue";
import ProblemsPanel from "../problems/ProblemsPanel.vue";
import ProblemsBar from "../problems/ProblemsBar.vue";
import EditorTabs from "./EditorTabs.vue";
import { useSession } from "./inject";
import { trackMode } from "@/lib/trackChanges/mode";

/** HyLiMo, sprotty and their worker are chunks of their own, fetched when a diagram opens. */
const HylimoEditor = defineAsyncComponent(() => import("../hylimo/HylimoEditor.vue"));
/** The draw.io pane (the web app itself is served from drawio/, loaded by its frame). */
const DrawioEditor = defineAsyncComponent(() => import("../drawio/DrawioEditor.vue"));

const { t } = useI18n();
const session = useSession();
const { tabs, ctx } = session;

const openFiles = computed(() =>
    tabs.openIds.value.map((id) => session.files.value.find((f) => f.id === id)).filter((f): f is EditorFile => !!f),
);
const NONE: Diagnostic[] = [];
/** Per open file, recomputed only with the build (stable arrays: no needless lint updates). */
const diagnosticsByFile = computed(() => {
    const all = session.builds.lastBuild.value?.diagnostics ?? [];
    return new Map(openFiles.value.map((f) => [f.id, diagnosticsFor(all, f.path)]));
});

/** The margin sits beside a text editor, not beside an image or PDF preview. */
const marginShown = computed(() => {
    const f = openFiles.value.find((x) => x.id === tabs.activeFileId.value);
    return reviewMargin.open && !!f && f.kind === "text" && previewKind(f) === "none";
});

const marginMounted = ref(false);
watch(marginShown, (v) => v && (marginMounted.value = true), { immediate: true });

/** Typing is possible directly (editors) or as tracked changes (lib/trackChanges/mode.ts). */
const tracking = trackMode(ctx);
function readOnly(f: EditorFile): boolean {
    return !tracking.state.value.writable || !!f.generated;
}
</script>

<template>
    <div class="flex h-full min-h-0 flex-col">
        <EditorTabs />
        <ResizablePanelGroup
            direction="vertical"
            :auto-save-id="splitterSaveId(ctx.projectId, 'problems')"
            class="min-h-0 flex-1"
        >
            <ResizablePanel id="editors" :order="1" :min-size="25" class="flex min-h-0 flex-col">
                <div class="flex min-h-0 flex-1">
                    <div class="flex min-h-0 min-w-0 flex-1 flex-col">
                        <template v-for="f in openFiles" :key="f.id">
                            <div v-show="f.id === tabs.activeFileId.value" class="flex min-h-0 flex-1 flex-col">
                                <FilePreview v-if="f.kind === 'binary' || previewKind(f) !== 'none'" :file="f" :active="f.id === tabs.activeFileId.value" />
                                <HylimoEditor
                                    v-else-if="isHylimoPath(f.path)"
                                    :file="f"
                                    :read-only="readOnly(f)"
                                    :diagnostics="diagnosticsByFile.get(f.id) ?? NONE"
                                    :active="f.id === tabs.activeFileId.value"
                                />
                                <DrawioEditor
                                    v-else-if="isDrawioPath(f.path)"
                                    :file="f"
                                    :read-only="readOnly(f)"
                                    :diagnostics="diagnosticsByFile.get(f.id) ?? NONE"
                                    :active="f.id === tabs.activeFileId.value"
                                />
                                <CodeEditor
                                    v-else
                                    :file="f"
                                    :read-only="readOnly(f)"
                                    :diagnostics="diagnosticsByFile.get(f.id) ?? NONE"
                                    :active="f.id === tabs.activeFileId.value"
                                />
                            </div>
                        </template>
                        <p v-if="!openFiles.length" class="flex flex-1 items-center justify-center p-6 text-center text-sm text-muted-foreground">
                            {{ t("editor.tabs.empty") }}
                        </p>
                    </div>
                    <!-- Hidden, not unmounted, once shown: replies being typed and the scroll survive the toggle. -->
                    <div
                        v-if="marginMounted"
                        v-show="marginShown"
                        class="relative flex min-h-0 min-w-52 shrink-0 flex-col border-l border-border"
                        :style="marginWidthStyle()"
                        data-testid="review-margin"
                    >
                        <MarginResizeHandle />
                        <ReviewMargin :file-id="tabs.activeFileId.value" />
                    </div>
                </div>
                <ProblemsBar v-if="!session.problemsOpen.value" />
            </ResizablePanel>
            <template v-if="session.problemsOpen.value">
                <ResizableHandle gap />
                <ResizablePanel id="problems" :order="2" :default-size="28" :min-size="12" class="flex min-h-0 flex-col border-t border-border">
                    <ProblemsPanel />
                </ResizablePanel>
            </template>
        </ResizablePanelGroup>
    </div>
</template>
