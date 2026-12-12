<script setup lang="ts">
/**
 * A small Monaco editor for one BibTeX entry (the paper's BibTeX dialog): the registered `bibtex`
 * language and app theme, line numbers, no glyph margin or folding; `errorLine` marks a parse error
 * the server reported. Framed like an input, since it sits in a dialog, not in an editor pane.
 */
import { onBeforeUnmount, onMounted, ref, watch } from "vue";
import { useI18n } from "vue-i18n";
import type * as Monaco from "monaco-editor";
import { appMonoFont, loadMonaco } from "@/components/editor/monaco/loader";
import { editorOptions } from "@/components/editor/monaco/options";
import { LANGUAGE_IDS, type MonacoApi } from "@/components/editor/monaco/types";

const props = defineProps<{ readOnly: boolean; errorLine: number | null; errorText?: string | null }>();
const text = defineModel<string>({ required: true });
const { t } = useI18n();
const host = ref<HTMLElement | null>(null);
let monaco: MonacoApi | null = null;
let editor: Monaco.editor.IStandaloneCodeEditor | null = null;
let model: Monaco.editor.ITextModel | null = null;
let unmounted = false;

function create(api: MonacoApi): void {
    monaco = api;
    model = api.editor.createModel(text.value, LANGUAGE_IDS.bibtex);
    model.updateOptions({ bracketColorizationOptions: { enabled: false, independentColorPoolPerBracketType: false } });
    editor = api.editor.create(host.value!, {
        ...editorOptions(appMonoFont(), props.readOnly, t("library.bibtex.readOnly")),
        model,
        glyphMargin: false,
        folding: false,
        fixedOverflowWidgets: false,
        contextmenu: false,
        ariaLabel: t("library.bibtex.title"),
    });
    model.onDidChangeContent(() => {
        if (model && model.getValue() !== text.value) text.value = model.getValue();
    });
    mark();
}

function mark(): void {
    if (!monaco || !model) return;
    const line = props.errorLine && props.errorLine <= model.getLineCount() ? props.errorLine : null;
    monaco.editor.setModelMarkers(model, "paper-bibtex", line ? [{
        severity: monaco.MarkerSeverity.Error, message: props.errorText ?? "",
        startLineNumber: line, startColumn: 1, endLineNumber: line, endColumn: model.getLineMaxColumn(line),
    }] : []);
    if (line) editor?.revealLineInCenterIfOutsideViewport(line);
}

onMounted(async () => {
    const api = await loadMonaco();
    if (!unmounted && host.value) create(api);
});
onBeforeUnmount(() => {
    unmounted = true;
    editor?.dispose();
    model?.dispose();
    editor = model = null;
});
watch(text, (value) => {
    if (model && model.getValue() !== value) model.setValue(value);
});
watch(() => props.readOnly, (readOnly) => editor?.updateOptions({ readOnly }));
watch(() => [props.errorLine, props.errorText], mark);
</script>

<template>
    <div class="h-64 overflow-hidden rounded-md border border-input bg-background focus-within:border-ring focus-within:ring-3 focus-within:ring-ring/50" data-paper-bibtex-editor>
        <div ref="host" class="h-full w-full" />
    </div>
</template>
