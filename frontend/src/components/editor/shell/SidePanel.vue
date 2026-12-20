<script setup lang="ts">
/**
 * The side panel of the project rail's current section: Files (+ outline), Search & replace,
 * Review (comments, claims, suggestions; ADR 11), Related work (compact paper list + add), Sources (compact source list + add), Git & history, Share & members. A panel stays mounted once shown (search results, scroll
 * positions and forms survive switching sections).
 */
import { reactive, watch, type Component } from "vue";
import type { SectionId } from "@/components/layout/nav";
import HistoryPanel from "../history/HistoryPanel.vue";
import SharePanel from "../share/SharePanel.vue";
import FilesPanel from "./FilesPanel.vue";
import RelatedPanel from "./RelatedPanel.vue";
import SearchPanel from "./SearchPanel.vue";
import ReviewPanel from "../annotations/panel/ReviewPanel.vue";
import SourcesPanel from "@/components/sources/SourcesPanel.vue";

const props = defineProps<{ section: SectionId }>();

const PANELS: Partial<Record<SectionId, Component>> = {
    files: FilesPanel,
    search: SearchPanel,
    review: ReviewPanel,
    related: RelatedPanel,
    sources: SourcesPanel,
    history: HistoryPanel,
    share: SharePanel,
};
const shown = reactive(new Set<SectionId>());
watch(() => props.section, (s) => shown.add(s), { immediate: true });
</script>

<template>
    <div class="flex h-full min-h-0 flex-col" :data-panel="section">
        <template v-for="(panel, id) in PANELS" :key="id">
            <div v-if="shown.has(id)" v-show="id === section" class="flex h-full min-h-0 flex-col">
                <component :is="panel" />
            </div>
        </template>
    </div>
</template>
