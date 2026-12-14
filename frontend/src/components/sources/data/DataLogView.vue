<script setup lang="ts">
/**
 * A log in the read-only Monaco text viewer: every line of the version (read from its bytes and
 * counted as the server counts them), the cited lines marked; selecting lines selects `L5-L9`.
 */
import { computed, ref, watch } from "vue";
import { useI18n } from "vue-i18n";
import { errorText } from "@/lib/api";
import { linesSelector, selectorLines, type LineSpan } from "@/lib/sources/address";
import MonacoText from "../MonacoText.vue";
import type { SourceViewerProps } from "../registry";
import { loadLogText } from "./logText";

const props = defineProps<SourceViewerProps>();
const emit = defineEmits<{ select: [selector: string] }>();
const { t } = useI18n();
const text = ref<string | null>(null);
const error = ref<string | null>(null);

watch(() => [props.source.id, props.version] as const, async ([id, version], _old, onCleanup) => {
    let stale = false;
    onCleanup(() => (stale = true));
    text.value = null;
    error.value = null;
    try {
        const value = await loadLogText(props.api, id, props.source.key, version);
        if (!stale) text.value = value;
    } catch (err) {
        if (!stale) error.value = errorText(err);
    }
}, { immediate: true });

const highlight = computed(() => (text.value === null ? null : selectorLines(props.selector, text.value)));

function lines(span: LineSpan) {
    if (props.mode !== "focus") emit("select", linesSelector(span.start, span.end));
}
</script>

<template>
    <div class="flex h-full min-h-0 flex-col" data-source-viewer="log">
        <p v-if="error" class="p-3 text-xs text-destructive">{{ error }}</p>
        <p v-else-if="text === null" class="p-3 text-xs text-muted-foreground">{{ t("shell.common.loading") }}</p>
        <MonacoText v-else :text="text" format="plaintext" read-only :highlight="highlight" :label="source.name" @lines="lines" />
    </div>
</template>
