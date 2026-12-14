/**
 * The language server side of one open diagram: a lease on the page's servers, the editor's model
 * bound to them (`document.ts`), the completion provider (once per page), and the
 * diagram config following the app theme and the toolbox's own toggles.
 */
import { ConfigNotification, UpdateEditorConfigNotification, type EditorConfig } from "@hylimo/diagram-protocol";
import type * as Monaco from "monaco-editor";
import type * as Y from "yjs";
import { onBeforeUnmount, onMounted, onUnmounted, ref, shallowRef } from "vue";
import type { ExportableDiagram } from "../diagrams/useDiagramExport";
import { loadMonaco } from "../monaco/loader";
import type { MonacoApi } from "../monaco/types";
import { useSession } from "../shell/inject";
import { onThemeChange, themedConfig } from "./canvas";
import { defaultEditorConfig } from "./defaults";
import { bindDocument } from "./document";
import { acquireLanguageServer, documentUri, type HylimoLanguageServer, type LanguageServerLease } from "./languageServer";
import { registerHylimoProviders } from "./providers";

/** The toolbox's toggles (open, snapping, grid), kept for the page like HyLiMo's own editor does. */
let editorConfig: EditorConfig = defaultEditorConfig;
let providers: Monaco.IDisposable[] | null = null;
let current: HylimoLanguageServer | undefined;

export interface BoundDiagram {
    server: HylimoLanguageServer;
    uri: string;
    editor: Monaco.editor.IStandaloneCodeEditor;
    ytext: Y.Text;
    monaco: MonacoApi;
}

/** The bound diagram as the generic PDF export sees it (`diagrams/useDiagramExport.ts`). */
export function exportable(b: BoundDiagram): ExportableDiagram {
    return {
        ytext: b.ytext,
        renderPdf: (source) => b.server.renderPdf(source),
        applyEdit(edit, origin) {
            const model = b.editor.getModel();
            if (!model) return;
            const [from, to] = [model.getPositionAt(edit.from), model.getPositionAt(edit.to)];
            const range = { startLineNumber: from.lineNumber, startColumn: from.column, endLineNumber: to.lineNumber, endColumn: to.column };
            b.editor.executeEdits(origin, [{ range, text: edit.text }]); // through the editor: undoable, into the Y.Text
        },
    };
}

export function useDiagramServer(fileId: string) {
    const session = useSession();
    const bound = shallowRef<BoundDiagram | null>(null);
    const failed = ref<string | null>(null);
    const stops: (() => void)[] = [];
    let lease: LanguageServerLease | null = null;
    let unmounted = false;

    function configure(server: HylimoLanguageServer): void {
        server.notify(ConfigNotification.type.method, themedConfig(editorConfig));
    }

    async function start(): Promise<void> {
        lease = acquireLanguageServer();
        const server = (current = lease.server);
        const [monaco, open] = await Promise.all([loadMonaco(), session.registry.waitFor(fileId)]);
        if (unmounted) return;
        providers ??= registerHylimoProviders(monaco, () => current);
        const model = open.editor.getModel()!;
        const uri = documentUri(fileId);
        stops.push(
            bindDocument(server, monaco, open.editor, model, uri),
            server.on<EditorConfig>(UpdateEditorConfigNotification.type.method, (c) => {
                editorConfig = c;
                configure(server);
            }),
            onThemeChange(() => configure(server)),
        );
        configure(server);
        bound.value = { server, uri, editor: open.editor, ytext: open.ytext, monaco };
        await server.ready;
    }

    onMounted(() => void start().catch((err) => (failed.value = err instanceof Error ? err.message : String(err))));
    onBeforeUnmount(() => (unmounted = true));
    // After the canvas (a child) closed its diagram: the document closes last.
    onUnmounted(() => {
        for (const stop of stops.splice(0)) stop();
        bound.value = null;
        lease?.release();
    });

    return { bound, failed };
}
