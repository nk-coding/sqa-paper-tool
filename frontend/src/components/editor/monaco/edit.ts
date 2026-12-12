/** Small edits through the public editor API (they reach Yjs like typing, and undo as one step). */
import type * as Monaco from "monaco-editor";

type Editor = Monaco.editor.IStandaloneCodeEditor;

/**
 * Replaces the selection with `text`, puts the cursor after it and focuses the editor. False when
 * nothing was changed (no model, or a read-only editor: executeEdits refuses those).
 */
export function insertAtCursor(editor: Editor, text: string, source = "sqa.insert"): boolean {
    const sel = editor.getSelection();
    if (!sel || !editor.executeEdits(source, [{ range: sel, text, forceMoveMarkers: true }])) return false;
    editor.focus();
    return true;
}

/** The text of the main selection ("" when empty). */
export function selectedText(editor: Editor): string {
    const sel = editor.getSelection();
    const model = editor.getModel();
    return sel && model ? model.getValueInRange(sel) : "";
}
