<script setup lang="ts">
/**
 * One open text file: a Monaco editor on its own model (`sqa:/<projectId>/<path>`), bound to the
 * file's live Y.Text by y-monaco (remote cursors named on hover, undo over Yjs that skips other
 * people's edits), read-only for viewers/commenters and generated files, the last build's
 * diagnostics as markers, compile and forward-search actions, track changes (typing kept out of the
 * shared text as the person's own pending changes, trackChanges/), and the LaTeX (M2) and annotation
 * (M3) contributions. Registers itself in the shell's registry so the context can reach it.
 *
 * The editor fills its pane edge to edge: the pane is the sheet, there is no inner input frame.
 */
import { inject, nextTick, onBeforeUnmount, onMounted, ref, watch } from "vue";
import { useI18n } from "vue-i18n";
import type * as Monaco from "monaco-editor";
import type { MonacoBinding } from "y-monaco";
import type { Awareness } from "y-protocols/awareness";
import { openYFile, staticYFile } from "@/lib/collab";
import { API_BASE } from "@/lib/api";
import { shareQuery } from "@/lib/writing/http";
import type { Diagnostic, EditorFile } from "@/lib/writing/types";
import { annotationContributions } from "./annotations";
import { EDITOR_CTX } from "./context";
import { glyphHoverGrace } from "./monaco/glyphHoverGrace";
import { appMonoFont, loadEditorKit, type EditorKit } from "./monaco/loader";
import { editorOptions, languageOf, modelUri } from "./monaco/options";
import { remoteCursorStyles } from "./monaco/remoteCursors";
import { setBuildMarkers, shellActions } from "./monaco/shellActions";
import { navActions } from "./monaco/navActions";
import { IS_MAC } from "@/components/layout/navShortcuts";
import { useNavHistory } from "@/stores/navHistory";
import type { ContributionArgs, EditorContribution, MonacoApi } from "./monaco/types";
import { yUndo } from "./monaco/undo";
import { useSession } from "./shell/inject";
import { trackChanges } from "./trackChanges";

const props = defineProps<{ file: EditorFile; readOnly: boolean; diagnostics: Diagnostic[]; active: boolean }>();

const { t } = useI18n();
const ctx = inject(EDITOR_CTX)!;
const session = useSession();
const nav = useNavHistory();
const host = ref<HTMLElement | null>(null);
const loading = ref(true);
const failed = ref<string | null>(null);

type Handle = Pick<ReturnType<typeof openYFile>, "ytext" | "synced" | "destroy"> & { awareness: Awareness };
let handle: Handle | null = null;
let monaco: MonacoApi | null = null;
let editor: Monaco.editor.IStandaloneCodeEditor | null = null;
let model: Monaco.editor.ITextModel | null = null;
let binding: MonacoBinding | null = null;
let disposables: Monaco.IDisposable[] = [];
let unmounted = false;

/** Guests never join the live room of the generated bibliography (it lists confidential papers);
 *  they read the filtered copy from the raw route instead. */
function openFile(): Handle {
    if (ctx.shareToken && props.file.generated) {
        const url = `${API_BASE}/projects/${encodeURIComponent(ctx.projectId)}/files/${encodeURIComponent(props.file.id)}/raw?${shareQuery({ shareToken: ctx.shareToken })}`;
        return staticYFile(async () => {
            const res = await fetch(url, { credentials: "include" });
            if (!res.ok) throw new Error(`HTTP ${res.status}`);
            return res.text();
        });
    }
    return openYFile(ctx.projectId, props.file.id, { shareToken: ctx.shareToken ?? undefined, user: ctx.user });
}

/** M2/M3 layers; one that fails leaves the editor usable. */
function applyContributions(kit: EditorKit, args: ContributionArgs): void {
    const contributions: [string, EditorContribution | null][] = [
        ["latex", kit.latexContributions],
        ...annotationContributions.map((c): [string, EditorContribution] => ["annotations", c]),
    ];
    for (const [name, contribute] of contributions) {
        if (!contribute) continue;
        try {
            disposables.push(...contribute(args));
        } catch (err) {
            console.error(`editor contribution "${name}" failed`, err);
        }
    }
}

function createEditor(kit: EditorKit, h: Handle): void {
    const api = kit.monaco;
    const uri = modelUri(api, ctx.projectId, props.file.path);
    api.editor.getModel(uri)?.dispose();
    model = api.editor.createModel("", languageOf(props.file.path, api.languages.getLanguages()), uri);
    // Always "\n": an empty model takes the platform's EOL (CRLF on Windows), the synced text then
    // arrives as CRLF, and y-monaco's model offsets no longer match the Y.Text (an edit lands one
    // character further per line break above it).
    model.setEOL(api.editor.EndOfLineSequence.LF);
    // A model option in Monaco (the editor option does not reach models created beforehand).
    model.updateOptions({ bracketColorizationOptions: { enabled: false, independentColorPoolPerBracketType: false } });
    editor = api.editor.create(host.value!, { ...editorOptions(appMonoFont(), props.readOnly, t("editor.file.readOnly")), model });
    binding = new kit.MonacoBinding(h.ytext, model, new Set([editor]), h.awareness);
    const args: ContributionArgs = { monaco: api, editor, model, ctx, file: props.file, ytext: h.ytext, synced: h.synced, readOnly: props.readOnly };
    const tracked = trackChanges(args, binding);
    disposables.push(
        ...tracked.disposables,
        remoteCursorStyles(h.awareness),
        glyphHoverGrace(editor),
        yUndo(api, editor, h.ytext, binding, { undo: t("editor.monaco.undo"), redo: t("editor.monaco.redo") }, tracked.undo),
        ...shellActions(api, editor, {
            compile: () => void ctx.compile(),
            showInPdf: (line, column) => ctx.revealInPdf(props.file.path, line, column - 1),
            labels: { compile: t("editor.build.compile"), showInPdf: t("editor.pdf.showInPdf") },
        }),
        ...navActions(api, editor, {
            back: () => void nav.back(), forward: () => void nav.forward(), record: (mode) => nav.record(mode),
            active: () => props.active, labels: { back: t("shell.navHistory.back"), forward: t("shell.navHistory.forward") }, mac: IS_MAC,
        }),
    );
    applyContributions(kit, args);
    session.registry.register(props.file.id, { editor, ytext: h.ytext, awareness: h.awareness, synced: h.synced });
}

function pushDiagnostics(): void {
    if (monaco && model && !loading.value) setBuildMarkers(monaco, model, props.diagnostics);
}

onMounted(async () => {
    let kit: EditorKit;
    try {
        handle = openFile();
        kit = await loadEditorKit();
    } catch (err) {
        failed.value = err instanceof Error ? err.message : String(err);
        return;
    }
    if (unmounted || !host.value) return;
    const h = handle;
    monaco = kit.monaco;
    createEditor(kit, h);
    void h.synced.then(() => {
        loading.value = false;
        pushDiagnostics();
    }, () => undefined);
});

onBeforeUnmount(() => {
    unmounted = true;
    session.registry.unregister(props.file.id);
    for (const d of disposables.splice(0)) d.dispose();
    binding?.destroy();
    editor?.dispose();
    model?.dispose();
    handle?.destroy();
    editor = model = binding = null;
});

watch(() => props.diagnostics, pushDiagnostics);
watch(() => props.readOnly, (readOnly) => editor?.updateOptions({ readOnly }));
// A tab shown again (v-show) measures itself once it is laid out.
watch(() => props.active, (a) => a && void nextTick(() => editor?.layout()));
</script>

<template>
    <div class="relative flex min-h-0 flex-1 flex-col overflow-hidden bg-background" data-testid="code-editor" :data-readonly="readOnly">
        <!-- monaco-component: Monaco's theme colours are declared on it, so widgets rendered beside the
             editor (the context menu's shadow root, fixed overflow widgets) inherit them. -->
        <div ref="host" class="sqa-monaco monaco-component min-h-0 flex-1 overflow-hidden" />
        <p v-if="failed" class="absolute inset-0 flex items-center justify-center p-6 text-center text-sm text-destructive">
            {{ t("editor.file.openFailed", { detail: failed }) }}
        </p>
        <p v-else-if="loading" class="pointer-events-none absolute top-2 right-4 text-[11px] text-muted-foreground">
            {{ t("editor.file.connecting") }}
        </p>
    </div>
</template>
