<script setup lang="ts">
/**
 * A data source (ADR 2 §11) in the viewer of its format: CSV/TSV as a virtualised grid (rows, a column
 * or a cell), JSON as a lazily expanding tree (a pointer), logs as read-only text (lines).
 */
import { computed } from "vue";
import type { SourceBrief } from "@/lib/sources/types";
import DataJsonTree from "../data/DataJsonTree.vue";
import DataLogView from "../data/DataLogView.vue";
import DataTable from "../data/DataTable.vue";
import { dataView } from "../data/dataFormat";
import type { SourceViewerProps } from "../registry";

const props = defineProps<SourceViewerProps>();
const emit = defineEmits<{ select: [selector: string]; saved: [source: SourceBrief] }>();
const VIEWS = { table: DataTable, json: DataJsonTree, log: DataLogView };
const view = computed(() => VIEWS[dataView(props.source.format)]);
</script>

<template>
    <component :is="view" v-bind="props" @select="(s: string) => emit('select', s)" @saved="(s: SourceBrief) => emit('saved', s)" />
</template>
