/**
 * A diagram's source edited through its Monaco editor rather than on the Y.Text directly: the edit
 * is undoable with the editor's undo and reaches the shared text through y-monaco like typing
 * (used for the export-target line, docs/develop/diagrams.md).
 */
import type * as Monaco from "monaco-editor";
import type { TextEdit } from "@/lib/diagrams/exportTarget";

export function applyThroughEditor(editor: Monaco.editor.IStandaloneCodeEditor, edit: TextEdit, origin: string): void {
    const model = editor.getModel();
    if (!model) return;
    const [from, to] = [model.getPositionAt(edit.from), model.getPositionAt(edit.to)];
    const range = { startLineNumber: from.lineNumber, startColumn: from.column, endLineNumber: to.lineNumber, endColumn: to.column };
    editor.executeEdits(origin, [{ range, text: edit.text }]);
}
