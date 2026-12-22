<script setup lang="ts">
/**
 * Code, logs and the fallback for kinds without a viewer of their own: the version's lines in
 * read-only Monaco (highlighting by the file's name or the format, nothing else), the cited lines marked;
 * selecting lines selects `L<a>-L<b>`.
 */
import { computed } from "vue";
import { useI18n } from "vue-i18n";
import { linesSelector, selectorLines, type LineSpan } from "@/lib/sources/address";
import MonacoText from "../MonacoText.vue";
import { languageFile } from "../monacoText";
import type { SourceViewerProps } from "../registry";
import { useSourceText } from "../useSourceText";

const props = defineProps<SourceViewerProps>();
const emit = defineEmits<{ select: [selector: string] }>();
const { t } = useI18n();
const { text, error } = useSourceText(() => ({ api: props.api, sourceId: props.source.id, key: props.source.key, version: props.version }));
const highlight = computed(() => (text.value === null ? null : selectorLines(props.selector, text.value)));
const format = computed(() => (props.source.kind === "code" ? props.source.format : "plaintext"));

function lines(span: LineSpan) {
    emit("select", linesSelector(span.start, span.end));
}
</script>

<template>
    <div class="flex h-full min-h-0 flex-col" data-source-viewer="text">
        <p v-if="error" class="p-3 text-xs text-destructive">{{ error }}</p>
        <p v-else-if="text === null" class="p-3 text-xs text-muted-foreground">{{ t("shell.common.loading") }}</p>
        <MonacoText v-else :text="text" :format="format" :file="languageFile(source)" read-only :highlight="highlight" :label="source.name" @lines="lines" />
    </div>
</template>
