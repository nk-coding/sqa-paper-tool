<script setup lang="ts">
/**
 * A phone screen without a mobile view of its own: its top bar (back up one level, or to the projects)
 * over the desktop's view of the route (the default slot, a RouterView) or, for a section whose desktop
 * home is a side panel (the Literature and Sources lists, Git & history, Share & members), that panel
 * across the screen (its header shows only its actions there, PanelHeader). The top bar's subtitle is the
 * project, or what the screen counts: the Literature screen's papers, as Verify shows its progress there.
 */
import { computed, defineAsyncComponent, type Component } from "vue";
import { useI18n } from "vue-i18n";
import { useProjectShell } from "@/components/layout/projectShell";
import { useRelatedPapers } from "@/components/related/useRelatedPapers";
import MobileTopBar from "./MobileTopBar.vue";
import type { MobileScreen } from "./tabs";

const props = defineProps<{ screen: MobileScreen; title: string }>();
const { t } = useI18n();
const shell = useProjectShell();

const PANELS: Partial<Record<MobileScreen, Component>> = {
    related: defineAsyncComponent(() => import("@/components/editor/shell/RelatedPanel.vue")),
    sources: defineAsyncComponent(() => import("@/components/sources/SourcesPanel.vue")),
    history: defineAsyncComponent(() => import("@/components/editor/history/HistoryPanel.vue")),
    share: defineAsyncComponent(() => import("@/components/editor/share/SharePanel.vue")),
};
/** One level up: a paper → the literature, a source → the sources, a report → the chat. */
const UP: Partial<Record<MobileScreen, "related" | "sources" | "chat">> = { paper: "related", source: "sources", report: "chat" };
const back = computed(() => {
    const up = UP[props.screen];
    if (up && shell) return shell.to(up);
    return shell?.guest ? null : { name: "projects" };
});
const papers = useRelatedPapers().store;
const subtitle = computed(() =>
    props.screen === "related" ? t("library.count", { n: papers.papers.length }, papers.papers.length) : shell?.project.value?.title ?? "");
const backLabel = computed(() => (UP[props.screen] ? t("mobile.top.back") : t("mobile.top.backToProjects")));
</script>

<template>
    <div class="flex min-h-0 flex-1 flex-col" :data-mobile-screen="screen">
        <MobileTopBar :title="title" :subtitle="subtitle" :back="back" :back-label="backLabel" :bell="!shell?.guest" />
        <div class="sheet mx-1.5 mb-1.5 flex min-h-0 flex-1 flex-col overflow-hidden">
            <component :is="PANELS[screen]" v-if="PANELS[screen]" />
            <slot v-else />
        </div>
    </div>
</template>
