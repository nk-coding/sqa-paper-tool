<script setup lang="ts">
/**
 * Two versions of a data source: CSV/TSV as a row diff; JSON (indented) and logs (their lines) in the
 * Monaco text diff.
 */
import { computed } from "vue";
import { dataView } from "../data/dataFormat";
import { loadJsonText, loadLogText } from "../data/logText";
import TableRowDiff from "../data/TableRowDiff.vue";
import type { SourceDiffProps } from "../registry";
import TextSourceDiff from "./TextSourceDiff.vue";

const props = defineProps<SourceDiffProps>();
const view = computed(() => dataView(props.source.format));
const load = (version: string) =>
    (view.value === "json" ? loadJsonText : loadLogText)(props.api, props.source.id, props.source.key, version);
</script>

<template>
    <TableRowDiff v-if="view === 'table'" v-bind="props" />
    <TextSourceDiff v-else v-bind="props" :load="load" :format="view === 'json' ? 'json' : 'plaintext'" />
</template>
