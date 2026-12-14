/**
 * Undo/redo of one editor over the shared Y.Text: a Y.UndoManager that tracks only this
 * binding's own changes, so Ctrl/Cmd+Z never takes back what a collaborator typed (Monaco's own
 * stack would, and its offsets go stale under remote edits). The cursor returns to where the
 * undone change was. While track changes is on, typing never reaches the Y.Text: `tracked` then
 * takes undo/redo over (the own tracked changes' history, trackChanges/tracker.ts).
 */
import * as Y from "yjs";
import type * as Monaco from "monaco-editor";
import type { MonacoApi } from "./types";

type Editor = Monaco.editor.IStandaloneCodeEditor;

const CURSOR = "cursor";

export interface TrackedUndo {
    active(): boolean;
    undo(): void;
    redo(): void;
}

export function yUndo(
    monaco: MonacoApi, editor: Editor, ytext: Y.Text, origin: unknown, labels: { undo: string; redo: string }, tracked?: TrackedUndo,
): Monaco.IDisposable {
    const um = new Y.UndoManager(ytext, { trackedOrigins: new Set([origin]) });
    const doc = ytext.doc!;

    const cursorRel = () => {
        const model = editor.getModel();
        const pos = editor.getPosition();
        return model && pos ? Y.createRelativePositionFromTypeIndex(ytext, model.getOffsetAt(pos)) : null;
    };
    const onAdded = (e: { stackItem: { meta: Map<string, unknown> } }) => {
        if (!e.stackItem.meta.has(CURSOR)) e.stackItem.meta.set(CURSOR, cursorRel());
    };
    const onPopped = (e: { stackItem: { meta: Map<string, unknown> } }) => {
        const rel = e.stackItem.meta.get(CURSOR) as Y.RelativePosition | null | undefined;
        const abs = rel ? Y.createAbsolutePositionFromRelativePosition(rel, doc) : null;
        const model = editor.getModel();
        if (!abs || !model) return;
        const pos = model.getPositionAt(abs.index);
        editor.setPosition(pos);
        editor.revealPositionInCenterIfOutsideViewport(pos);
    };
    um.on("stack-item-added", onAdded);
    um.on("stack-item-popped", onPopped);

    const { KeyMod, KeyCode } = monaco;
    const readOnly = () => editor.getOption(monaco.editor.EditorOption.readOnly);
    // Actions, not addCommand: their keybindings are scoped to this editor and disposable.
    const actions = [
        editor.addAction({
            id: "sqa.undo", label: labels.undo, keybindings: [KeyMod.CtrlCmd | KeyCode.KeyZ],
            run: () => void (tracked?.active() ? tracked.undo() : readOnly() || um.undo()),
        }),
        editor.addAction({
            id: "sqa.redo", label: labels.redo,
            keybindings: [KeyMod.CtrlCmd | KeyMod.Shift | KeyCode.KeyZ, KeyMod.CtrlCmd | KeyCode.KeyY],
            run: () => void (tracked?.active() ? tracked.redo() : readOnly() || um.redo()),
        }),
    ];

    return {
        dispose() {
            um.off("stack-item-added", onAdded);
            um.off("stack-item-popped", onPopped);
            for (const a of actions) a.dispose();
            um.destroy();
        },
    };
}
