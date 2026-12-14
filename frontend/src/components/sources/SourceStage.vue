<script setup lang="ts">
/**
 * A source in its kind's viewer (registry.ts), or two of its versions compared (`compare` = the older
 * version): the one place the source view, the evidence picker and Verify's evidence pane show a source.
 */
import { computed } from "vue";
import type { SourcesApi } from "@/lib/sources/api";
import type { SourceBrief } from "@/lib/sources/types";
import { viewerFor, type SourceViewerMode } from "./registry";

const props = defineProps<{
    api: SourcesApi;
    source: SourceBrief;
    version: string;
    head: boolean;
    selector: string;
    mode: SourceViewerMode;
    editable?: boolean;
    /** Compare `compare` (older) with `version`; the cited span before is `compareSelector`. */
    compare?: string | null;
    compareSelector?: string | null;
}>();
const emit = defineEmits<{ select: [selector: string]; saved: [source: SourceBrief] }>();
const entry = computed(() => viewerFor(props.source.kind));
</script>

<template>
    <div class="flex h-full min-h-0 flex-col" :data-source-stage="source.kind">
        <component
            :is="entry.diff"
            v-if="compare"
            :key="`diff:${source.id}`"
            :api="api"
            :source="source"
            :from="compare"
            :to="version"
            :from-selector="compareSelector ?? selector"
            :to-selector="selector"
        />
        <component
            :is="entry.viewer"
            v-else
            :key="`view:${source.id}:${mode}`"
            :api="api"
            :source="source"
            :version="version"
            :head="head"
            :selector="selector"
            :mode="mode"
            :editable="!!editable && head && mode === 'view'"
            @select="(s: string) => emit('select', s)"
            @saved="(s: SourceBrief) => emit('saved', s)"
        />
    </div>
</template>
