<script setup lang="ts">
/**
 * A source's text in Monaco: read-only for code, logs and the fallback, editable for a note on its
 * head (editors). `highlight` marks the cited lines and is revealed when it changes; a selection
 * emits the whole lines it covers; `file` (its name) decides the language, else `format`; `mark` (character offsets) marks an exact passage inside them. Fills its
 * pane edge to edge (CLAUDE.md: Monaco has no frame).
 */
import { onBeforeUnmount, onMounted, ref, watch } from "vue";
import { useI18n } from "vue-i18n";
import type * as Monaco from "monaco-editor";
import { loadMonaco } from "@/components/editor/monaco/loader";
import type { MonacoApi } from "@/components/editor/monaco/types";
import type { LineSpan } from "@/lib/sources/address";
import { citedDecorations, monacoLanguage, selectedLines, viewerOptions } from "./monacoText";

const props = defineProps<{
    text: string; format?: string | null; file?: string | null; readOnly?: boolean; highlight?: LineSpan | null; mark?: { start: number; end: number } | null; label?: string;
}>();
/** `height`: the content's height in pixels (wrapped lines included), for a host that sizes itself to it. */
const emit = defineEmits<{ lines: [span: LineSpan]; change: [text: string]; height: [px: number] }>();
const { t } = useI18n();
const host = ref<HTMLElement | null>(null);
let monaco: MonacoApi | null = null;
let editor: Monaco.editor.IStandaloneCodeEditor | null = null;
let model: Monaco.editor.ITextModel | null = null;
let marks: Monaco.editor.IEditorDecorationsCollection | null = null;
let unmounted = false;

function create(api: MonacoApi): void {
    monaco = api;
    model = api.editor.createModel(props.text, monacoLanguage(api, props.format, props.file));
    editor = api.editor.create(host.value!, { ...viewerOptions(props.readOnly !== false, t("sources.viewer.readOnly"), props.label ?? ""), model });
    marks = editor.createDecorationsCollection(decorations());
    reveal();
    editor.onDidChangeCursorSelection((e) => {
        const span = selectedLines(e.selection);
        if (span && e.source !== "api") emit("lines", span);
    });
    model.onDidChangeContent(() => model && emit("change", model.getValue()));
    editor.onDidContentSizeChange((e) => e.contentHeightChanged && emit("height", e.contentHeight));
    emit("height", editor.getContentHeight());
}

function decorations(): Monaco.editor.IModelDeltaDecoration[] {
    const lines = citedDecorations(props.highlight ?? null);
    if (!model || !props.mark) return lines;
    const [a, b] = [model.getPositionAt(props.mark.start), model.getPositionAt(props.mark.end)];
    const range = { startLineNumber: a.lineNumber, startColumn: a.column, endLineNumber: b.lineNumber, endColumn: b.column };
    return [...lines, { range, options: { inlineClassName: "src-cited-text" } }];
}

function reveal(): void {
    const span = props.highlight;
    if (editor && span) editor.revealLinesInCenterIfOutsideViewport(span.start, span.end);
}

onMounted(async () => {
    const api = await loadMonaco();
    if (!unmounted && host.value) create(api);
});
onBeforeUnmount(() => {
    unmounted = true;
    editor?.dispose();
    model?.dispose();
    editor = model = marks = null;
});
watch(() => props.text, (text) => {
    if (model && model.getValue() !== text) model.setValue(text);
});
watch(() => [props.format, props.file], () => monaco && model && monaco.editor.setModelLanguage(model, monacoLanguage(monaco, props.format, props.file)));
watch(() => props.readOnly, (readOnly) => editor?.updateOptions({ readOnly: readOnly !== false }));
watch(() => [props.highlight?.start, props.highlight?.end, props.mark?.start, props.mark?.end], () => {
    marks?.set(decorations());
    reveal();
});

defineExpose({ focus: () => editor?.focus() });
</script>

<template>
    <div ref="host" class="sqa-monaco h-full min-h-0 w-full" data-source-text />
</template>
