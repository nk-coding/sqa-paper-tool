/** Reading the editor through its public API. */
import type * as Monaco from "monaco-editor";

type Editor = Monaco.editor.IStandaloneCodeEditor;

/** The text of the main selection ("" when empty). */
export function selectedText(editor: Editor): string {
    const sel = editor.getSelection();
    const model = editor.getModel();
    return sel && model ? model.getValueInRange(sel) : "";
}
