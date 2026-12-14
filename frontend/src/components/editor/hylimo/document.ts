/**
 * One `.hyl` editor's model, wired to the HyLiMo language server: every change goes to the server
 * as incremental changes (not the full text: during a drag the server shifts the ranges it is
 * editing by exactly these, and a full-text change would leave them stale and make it insert a
 * second `layout { }` per step), its diagnostics come back as markers, the edits a
 * drag on the canvas produces are written into the model (and from there by y-monaco into the
 * live Y.Text, so collaborators see them and Ctrl+Z takes them back), and "show in source" from
 * the canvas selects the range.
 */
import { PublishDocumentRevealNotification, type PublishDocumentRevealParams } from "@hylimo/diagram-protocol";
import type * as Monaco from "monaco-editor";
import type { Diagnostic, PublishDiagnosticsParams, Range, TextEdit } from "vscode-languageserver-protocol";
import type { MonacoApi } from "../monaco/types";
import type { HylimoLanguageServer } from "./languageServer";

type Editor = Monaco.editor.IStandaloneCodeEditor;
type Model = Monaco.editor.ITextModel;

const OWNER = "hylimo";

/** An LSP range as a Monaco range, clamped to the model (a range "to the end" is line 2^31). */
export function toMonacoRange(model: Pick<Model, "validateRange">, range: Range): Monaco.IRange {
    return model.validateRange({
        startLineNumber: range.start.line + 1, startColumn: range.start.character + 1,
        endLineNumber: range.end.line + 1, endColumn: range.end.character + 1,
    } as Monaco.Range);
}

function toMarker(monaco: MonacoApi, model: Model, d: Diagnostic): Monaco.editor.IMarkerData {
    const { MarkerSeverity } = monaco;
    const severity = d.severity === 1 ? MarkerSeverity.Error : d.severity === 2 ? MarkerSeverity.Warning : MarkerSeverity.Info;
    return { ...toMonacoRange(model, d.range), message: d.message, severity, source: "HyLiMo" };
}

/** Writes the server's edits into the editor (one simultaneous edit, like Monaco's own). */
function editSink(monaco: MonacoApi, editor: Editor, model: Model) {
    return (edits: TextEdit[]): boolean => {
        if (model.isDisposed() || editor.getOption(monaco.editor.EditorOption.readOnly)) return false;
        editor.executeEdits(OWNER, edits.map((e) => ({ range: toMonacoRange(model, e.range), text: e.newText, forceMoveMarkers: true })));
        return true;
    };
}

function reveal(editor: Editor, model: Model, params: PublishDocumentRevealParams): void {
    const range = toMonacoRange(model, params.range);
    editor.setSelection(range);
    editor.revealRangeInCenterIfOutsideViewport(range);
}

/**
 * A Monaco content change as LSP incremental changes, applied one after another: the ranges are
 * all against the text before the edit, so from the last one in the text to the first.
 */
export function toContentChanges(changes: readonly Monaco.editor.IModelContentChange[]): { range: Range; text: string }[] {
    return [...changes].sort((a, b) => b.rangeOffset - a.rangeOffset).map((c) => ({
        range: {
            start: { line: c.range.startLineNumber - 1, character: c.range.startColumn - 1 },
            end: { line: c.range.endLineNumber - 1, character: c.range.endColumn - 1 },
        },
        text: c.text,
    }));
}

/** Models of open diagrams by their Monaco uri → the server's document uri (for the providers). */
export const documentUris = new Map<string, string>();

export function bindDocument(server: HylimoLanguageServer, monaco: MonacoApi, editor: Editor, model: Model, uri: string): () => void {
    let version = 1;
    server.notify("textDocument/didOpen", { textDocument: { uri, languageId: "hylimo", version, text: model.getValue() } });
    documentUris.set(model.uri.toString(), uri);
    const changed = model.onDidChangeContent((e) => {
        version += 1;
        server.notify("textDocument/didChange", { textDocument: { uri, version }, contentChanges: toContentChanges(e.changes) });
    });
    const off = [
        server.on<PublishDiagnosticsParams>("textDocument/publishDiagnostics", (p) => {
            if (p.uri === uri && !model.isDisposed()) monaco.editor.setModelMarkers(model, OWNER, p.diagnostics.map((d) => toMarker(monaco, model, d)));
        }),
        server.on<PublishDocumentRevealParams>(PublishDocumentRevealNotification.type.method, (p) => p.uri === uri && reveal(editor, model, p)),
        server.attach(uri, editSink(monaco, editor, model)),
    ];
    return () => {
        changed.dispose();
        for (const fn of off) fn();
        documentUris.delete(model.uri.toString());
        if (!model.isDisposed()) monaco.editor.setModelMarkers(model, OWNER, []);
        server.notify("textDocument/didClose", { textDocument: { uri } });
    };
}
