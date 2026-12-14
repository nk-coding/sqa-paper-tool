<script setup lang="ts">
/**
 * A note: its Markdown in Monaco, editable for editors on the head version (saved debounced, every
 * save a new version), read-only otherwise. A selection cites lines (`L3-L5`) or the paragraphs it
 * touches (`p:2-3`), switched above the text; pending text is saved before a selection is cited, so
 * the selector names lines of a version the server has.
 */
import { computed, onBeforeUnmount, ref, watch } from "vue";
import { useI18n } from "vue-i18n";
import { useEventListener } from "@vueuse/core";
import Segmented from "@/components/editor/shell/Segmented.vue";
import { linesSelector, paragraphsTouching, selectorLines, type LineSpan } from "@/lib/sources/address";
import type { SourceBrief } from "@/lib/sources/types";
import MonacoText from "../MonacoText.vue";
import { createNoteSaver, type SaveState } from "../noteSaver";
import type { SourceViewerProps } from "../registry";
import { loadSourceText } from "../useSourceText";

type Unit = "lines" | "paragraphs";
const props = defineProps<SourceViewerProps>();
const emit = defineEmits<{ select: [selector: string]; saved: [source: SourceBrief] }>();
const { t } = useI18n();
const text = ref<string | null>(null);
const error = ref<string | null>(null);
const unit = ref<Unit>(props.selector.startsWith("p:") ? "paragraphs" : "lines");
const saveState = ref<SaveState>("saved");
/** Versions this viewer saved itself: reaching one of them keeps the text being typed. */
const own = new Set<string>();

const saver = createNoteSaver(async (value) => {
    const row = await props.api.saveNote(props.source.key, value);
    if (row.head) own.add(row.head.version);
    emit("saved", row);
}, (s) => (saveState.value = s));

watch(() => [props.source.id, props.version] as const, async ([id, version]) => {
    if (own.has(version) && text.value !== null) return;
    error.value = null;
    try {
        const value = await loadSourceText(props.api, id, props.source.key, version, true);
        text.value = value;
        saver.reset(value);
    } catch (err) {
        error.value = String((err as Error)?.message ?? err);
    }
}, { immediate: true });

const highlight = computed(() => (text.value === null ? null : selectorLines(props.selector, text.value)));
const UNITS = computed(() => [
    { value: "lines" as const, label: t("sources.note.lines") },
    { value: "paragraphs" as const, label: t("sources.note.paragraphs") },
]);
const stateText = computed(() => (props.editable ? t(`sources.note.state.${saveState.value}`) : ""));

function changed(value: string) {
    if (!props.editable || value === text.value) return;
    text.value = value;
    saver.change(value);
}

async function lines(span: LineSpan) {
    if (text.value === null) return;
    const selector = unit.value === "paragraphs" ? paragraphsTouching(text.value, span) : linesSelector(span.start, span.end);
    if (!selector) return;
    if (props.editable) await saver.flush();
    emit("select", selector);
}

useEventListener(window, "beforeunload", () => void saver.flush());
onBeforeUnmount(() => saver.dispose());
defineExpose({ flush: () => saver.flush() });
</script>

<template>
    <div class="flex h-full min-h-0 flex-col" data-source-viewer="note">
        <div v-if="mode === 'view'" class="flex h-8 shrink-0 items-center gap-2 px-2 text-[11px] text-muted-foreground">
            <span>{{ t("sources.note.cite") }}</span>
            <Segmented v-model="unit" size="row" :options="UNITS" :label="t('sources.note.cite')" data-note-unit />
            <span class="ml-auto tabular-nums" :class="saveState === 'failed' && 'text-destructive'" data-note-state>{{ stateText }}</span>
        </div>
        <p v-if="error" class="p-3 text-xs text-destructive">{{ error }}</p>
        <p v-else-if="text === null" class="p-3 text-xs text-muted-foreground">{{ t("shell.common.loading") }}</p>
        <div v-else class="min-h-0 flex-1">
            <MonacoText :text="text" format="markdown" :read-only="!editable" :highlight="highlight" :label="source.name" @lines="lines" @change="changed" />
        </div>
    </div>
</template>
