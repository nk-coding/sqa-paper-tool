<script setup lang="ts">
/**
 * One open project (docs/REORG.md §5): the project rail (activity bar), the side panel of the
 * current section (Files + outline, Search, Review, Related-work list, Git & history, Share & members;
 * resizable, collapsed by clicking the active rail item) and the main area — the manuscript
 * (editor + PDF), or the section's own view (related work, paper reader, chat,
 * reports) from the child route. The editor stays mounted behind those
 * views once shown, so open documents keep their state.
 *
 * Provides EDITOR_SESSION / EDITOR_CTX (editor parts) and PROJECT_SHELL (the hosted views).
 */
import { computed, defineAsyncComponent, onBeforeUnmount, provide, ref, watch } from "vue";
import { useI18n } from "vue-i18n";
import { RouterView, useRoute, useRouter } from "vue-router";
import { useEventListener } from "@vueuse/core";
import { ResizableHandle, ResizablePanel, ResizablePanelGroup } from "@/components/ui/resizable";
import NavHistoryButtons from "@/components/layout/NavHistoryButtons.vue";
import ProjectRail from "@/components/layout/ProjectRail.vue";
import { useNavHistoryBinding } from "@/components/layout/useNavHistoryBinding";
import { defaultSection, sectionById, visibleSections, type SectionId } from "@/components/layout/nav";
import { createProjectShell, PROJECT_SHELL, type ProjectShell } from "@/components/layout/projectShell";
import { splitterSaveId } from "@/lib/writing/prefs";
import { reviewMargin } from "@/lib/annotations/margin";
import ReviewBadge from "../annotations/panel/ReviewBadge.vue";
import { EDITOR_CTX } from "../context";
import { selectedText } from "../monaco/edit";
import { loadEditorKit } from "../monaco/loader";
import { createLeftPane, LEFT_PANE, searchSeed } from "../search/leftPane";
import EditorWorkspace from "./EditorWorkspace.vue";
import NoManuscript from "./NoManuscript.vue";
import ProjectTitle from "./ProjectTitle.vue";
import RightPanelToggle from "./RightPanelToggle.vue";
import SidePanel from "./SidePanel.vue";
import { SASH_BELOW_BAR, SHELL_PAD, WORKBENCH_BAR } from "./bar";
import { vTitlebarInset } from "@/components/layout/windowControls";
import { useCollapsiblePanel } from "./collapsible";
import { EDITOR_SESSION } from "./inject";
import { useRightPanel } from "./rightPanel";
import type { EditorSession } from "./session";

/** The chat dock (and its markdown renderer) loads only when the right panel first opens. */
const ChatDock = defineAsyncComponent(() => import("@/components/chat/ChatDock.vue"));

const props = defineProps<{ session: EditorSession; shareToken: string | null }>();
const { t } = useI18n();
const route = useRoute();
const router = useRouter();
const s = props.session;
const guest = !!props.shareToken;

const shell: ProjectShell = createProjectShell(s, props.shareToken, {
    side: computed(() => panelShown.value),
    right: computed(() => rightShown.value),
});
const to = shell.to;
provide(EDITOR_SESSION, s);
provide(EDITOR_CTX, s.ctx);
provide(PROJECT_SHELL, shell);
// Back/forward like VS Code (Alt+← / Alt+→, mouse buttons 4/5): docs/develop/navigation-history.md.
useNavHistoryBinding(s);

const sections = computed(() => visibleSections({ guest, manuscript: s.manuscript.value }));
const sectionId = computed<SectionId | null>(() => route.meta.section ?? null);
const section = computed(() => (sectionId.value ? sectionById(sectionId.value) : null));
/** Sections without a view of their own keep the manuscript in the main area. */
const mainIsEditor = computed(() => !section.value || !section.value.view);
const editorShown = computed(() => mainIsEditor.value && s.manuscript.value);
const panelShown = computed(() => !!section.value?.panel && s.sidePanel.value);
/** The side panel's section: the current one, or the last one with a panel (kept while collapsed). */
const panelSection = ref<SectionId | null>(null);
watch(section, (sec) => sec?.panel && (panelSection.value = sec.id), { immediate: true });
// Hidden panels collapse to 0 instead of unmounting (file tree, outline, search results, the dock's
// composer survive); dragging one shut closes it like its toggle.
const { bind: bindSide, changed: sideChanged } = useCollapsiblePanel(() => panelShown.value, (open) => (s.sidePanel.value = open));
const editorMounted = ref(false);
watch(editorShown, (v) => v && (editorMounted.value = true), { immediate: true });
// Monaco (+ the LaTeX layer) starts loading as soon as the project is known to have a manuscript,
// not when the file list has arrived and the first editor mounts.
watch(() => !!s.project.value && s.manuscript.value, (v) => v && void loadEditorKit().catch(() => undefined), { immediate: true });

// The Review panel (ADR 11) is open while it is the side panel on screen; whatever opens an item
// (Ctrl/Cmd+click on a highlight, a PDF mark, a draft, a deep link) opens it through the rail's section.
watch(() => panelShown.value && sectionId.value === "review", (open) => (reviewMargin.open = open), { immediate: true });
onBeforeUnmount(reviewMargin.attach((open) => {
    if (!open) {
        if (sectionId.value === "review") s.sidePanel.value = false;
        return;
    }
    s.sidePanel.value = true;
    if (sectionId.value !== "review" && s.manuscript.value) return router.push(to("review"));
}));
onBeforeUnmount(() => (reviewMargin.open = false));

// `/p/:id` alone, or a section this viewer does not have (no manuscript, guest): the default section
// (keeping the query, e.g. an open settings dialog `?projectSettings=…`).
watch(
    [() => s.project.value, sectionId],
    ([p, id]) => {
        if (!p) return;
        const allowed = sections.value.some((x) => x.id === id);
        if (!allowed) void router.replace(to(defaultSection(s.manuscript.value), {}, route.query as Record<string, string>));
    },
    { immediate: true },
);

// The tab is named after the section and the project (no product name).
watch(
    [() => s.ctx.title.value, section],
    ([title, sec]) => (document.title = [sec ? t(sec.label) : "", title].filter(Boolean).join(" · ")),
    { immediate: true },
);

// Ctrl/Cmd+Shift+F from anywhere in the project: the search panel, seeded with the editor's selection.
const leftPane = createLeftPane(() => {
    s.sidePanel.value = true;
    if (sectionId.value !== "search") void router.push(to("search"));
});
provide(LEFT_PANE, leftPane);
useEventListener(window, "keydown", (e: KeyboardEvent) => {
    if (!s.manuscript.value || !(e.ctrlKey || e.metaKey) || !e.shiftKey || e.altKey || e.key.toLowerCase() !== "f") return;
    e.preventDefault();
    const editor = s.ctx.getEditor();
    leftPane.openSearch(editor ? searchSeed(selectedText(editor)) : "");
}, { capture: true });

// The right side panel (agent chat): not beside the chat section itself. Ctrl/Cmd+Alt+B toggles it.
const rightPanel = useRightPanel();
const rightShown = computed(() => rightPanel.open.value && sectionId.value !== "chat");
/** The dock (and its markdown) loads when the panel first opens, then stays. */
const dockMounted = ref(false);
watch(rightShown, (v) => v && (dockMounted.value = true), { immediate: true });
const { bind: bindRight, changed: rightChanged } = useCollapsiblePanel(() => rightShown.value, (open) => (rightPanel.open.value = open));
useEventListener(window, "keydown", (e: KeyboardEvent) => {
    if (!(e.ctrlKey || e.metaKey) || !e.altKey || e.shiftKey || e.code !== "KeyB") return;
    e.preventDefault();
    rightPanel.toggle();
}, { capture: true });
</script>

<template>
    <div class="flex h-full min-h-0 w-full">
        <ProjectRail
            :sections="sections"
            :active="sectionId"
            :panel-open="s.sidePanel.value"
            :guest="guest"
            :route-for="(id) => to(id)"
            @toggle-panel="s.sidePanel.value = !s.sidePanel.value"
            @open-panel="s.sidePanel.value = true"
        >
            <template #badge="{ section: id }"><ReviewBadge v-if="id === 'review'" /></template>
        </ProjectRail>
        <!-- SHELL_PAD = the rail's padding: the top bar is the logo's cell (layout/topBar.ts). -->
        <div class="flex min-w-0 flex-1 flex-col" :class="SHELL_PAD">
            <ResizablePanelGroup direction="horizontal" :auto-save-id="splitterSaveId(s.ctx.projectId, 'shell')" class="min-h-0 flex-1">
                <ResizablePanel
                    id="side"
                    :ref="bindSide"
                    :order="1"
                    :default-size="20"
                    :min-size="12"
                    :max-size="45"
                    collapsible
                    :collapsed-size="0"
                    class="flex min-h-0 flex-col overflow-hidden data-[state=collapsed]:invisible"
                    @collapse="sideChanged"
                    @expand="sideChanged"
                >
                    <div v-titlebar-inset :class="WORKBENCH_BAR"><NavHistoryButtons /><ProjectTitle /></div>
                    <div class="sheet flex min-h-0 flex-1 flex-col overflow-hidden" data-testid="side-panel">
                        <SidePanel v-if="panelSection" :section="panelSection" />
                    </div>
                </ResizablePanel>
                <ResizableHandle v-show="panelShown" gap :disabled="!panelShown" :style="SASH_BELOW_BAR" />
                <ResizablePanel id="main" :order="2" :min-size="30" class="flex min-h-0 min-w-0 flex-col">
                    <EditorWorkspace v-if="editorMounted" v-show="editorShown" :active="editorShown" />
                    <div v-if="!mainIsEditor" class="flex min-h-0 flex-1 flex-col" data-testid="project-main">
                        <RouterView />
                    </div>
                    <NoManuscript v-else-if="!s.manuscript.value && s.project.value" />
                </ResizablePanel>
                <ResizableHandle v-show="rightShown" gap :disabled="!rightShown" :style="SASH_BELOW_BAR" />
                <ResizablePanel
                    id="right"
                    :ref="bindRight"
                    :order="3"
                    :default-size="24"
                    :min-size="16"
                    :max-size="45"
                    collapsible
                    :collapsed-size="0"
                    class="flex min-h-0 flex-col overflow-hidden data-[state=collapsed]:invisible"
                    @collapse="rightChanged"
                    @expand="rightChanged"
                >
                    <div v-titlebar-inset :class="[WORKBENCH_BAR, 'justify-end']"><RightPanelToggle /></div>
                    <div class="sheet flex min-h-0 flex-1 flex-col overflow-hidden" data-testid="right-panel">
                        <ChatDock v-if="dockMounted" />
                    </div>
                </ResizablePanel>
            </ResizablePanelGroup>
        </div>
    </div>
</template>
