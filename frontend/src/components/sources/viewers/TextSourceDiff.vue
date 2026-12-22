<script setup lang="ts">
/**
 * Two versions of a text source side by side (Monaco's diff, read-only): older left, newer right, each
 * side with its cited span marked (the evidence's previous span amber, its current one blue).
 */
import { computed, onBeforeUnmount, onMounted, ref, watch } from "vue";
import { useI18n } from "vue-i18n";
import type * as Monaco from "monaco-editor";
import { loadMonaco } from "@/components/editor/monaco/loader";
import { errorText } from "@/lib/api";
import { selectorLines } from "@/lib/sources/address";
import { citedDecorations, languageFile, monacoLanguage, viewerOptions } from "../monacoText";
import type { SourceDiffProps } from "../registry";
import { loadSourceText } from "../useSourceText";

/** `load`/`format`: a kind's own text of a version (data: a log's lines, JSON indented) and language. */
const props = defineProps<SourceDiffProps & { load?: (version: string) => Promise<string>; format?: string }>();
const { t } = useI18n();
const host = ref<HTMLElement | null>(null);
const error = ref<string | null>(null);
const loading = ref(true);
let diff: Monaco.editor.IStandaloneDiffEditor | null = null;
let models: Monaco.editor.ITextModel[] = [];
let unmounted = false;
const format = computed(() => props.format ?? (props.source.kind === "code" ? props.source.format : props.source.kind === "note" ? "markdown" : "plaintext"));

function dispose() {
    diff?.dispose();
    models.forEach((m) => m.dispose());
    diff = null;
    models = [];
}

async function show() {
    loading.value = true;
    error.value = null;
    try {
        const load = (v: string) => props.load?.(v) ?? loadSourceText(props.api, props.source.id, props.source.key, v);
        const [api, before, after] = await Promise.all([loadMonaco(), load(props.from), load(props.to)]);
        if (unmounted || !host.value) return;
        dispose();
        const lang = monacoLanguage(api, format.value, props.format ? null : languageFile(props.source));
        models = [api.editor.createModel(before, lang), api.editor.createModel(after, lang)];
        diff = api.editor.createDiffEditor(host.value, {
            ...viewerOptions(true, t("sources.viewer.readOnly"), props.source.name),
            renderSideBySide: true, originalEditable: false, renderOverviewRuler: false, hideUnchangedRegions: { enabled: false },
        });
        diff.setModel({ original: models[0], modified: models[1] });
        diff.getOriginalEditor().createDecorationsCollection(citedDecorations(selectorLines(props.fromSelector, before), true));
        const now = selectorLines(props.toSelector, after);
        diff.getModifiedEditor().createDecorationsCollection(citedDecorations(now));
        if (now) diff.getModifiedEditor().revealLinesInCenter(now.start, now.end);
    } catch (err) {
        error.value = errorText(err);
    } finally {
        loading.value = false;
    }
}

onMounted(show);
onBeforeUnmount(() => {
    unmounted = true;
    dispose();
});
watch(() => [props.from, props.to, props.fromSelector, props.toSelector, props.source.id], show);
</script>

<template>
    <div class="relative flex h-full min-h-0 flex-col" data-source-diff>
        <p v-if="error" class="p-3 text-xs text-destructive">{{ error }}</p>
        <p v-else-if="loading" class="absolute inset-x-0 top-0 p-3 text-xs text-muted-foreground">{{ t("shell.common.loading") }}</p>
        <div ref="host" class="sqa-monaco min-h-0 w-full flex-1" />
    </div>
</template>
