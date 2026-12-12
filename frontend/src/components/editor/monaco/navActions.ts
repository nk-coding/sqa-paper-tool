/**
 * The editor's part of the navigation history (stores/navHistory.ts): the actions "Go back" and
 * "Go forward" (Alt+← / Alt+→, macOS Ctrl+- / Ctrl+Shift+-, as in VS Code; Monaco binds Alt+← / →
 * only on macOS, to word moves, which stay) and the cursor reports: a cursor move of the active
 * editor is recorded (`auto`: more than ten lines away is a new entry), one caused by an edit
 * (typing, pasting, undo, a collaborator's change) only updates the current entry (`track`).
 * The shell's window listener takes the keys first (useNavHistoryBinding.ts); the actions make
 * them visible in the command palette.
 */
import type * as Monaco from "monaco-editor";
import type { RecordMode } from "@/lib/navHistory";
import type { MonacoApi } from "./types";

type Editor = Monaco.editor.IStandaloneCodeEditor;

export interface NavActionOptions {
    back(): void;
    forward(): void;
    record(mode: RecordMode): void;
    /** This editor is the one on screen (its cursor is the user's place). */
    active(): boolean;
    labels: { back: string; forward: string };
    mac: boolean;
}

/** Keeps `true` from a content change until the cursor event it causes (same task) has passed. */
function editFlag(editor: Editor): { editing(): boolean; sub: Monaco.IDisposable } {
    let editing = false;
    const sub = editor.onDidChangeModelContent(() => {
        editing = true;
        queueMicrotask(() => (editing = false));
    });
    return { editing: () => editing, sub };
}

export function navActions(monaco: MonacoApi, editor: Editor, opts: NavActionOptions): Monaco.IDisposable[] {
    const { KeyMod, KeyCode } = monaco;
    const keys = opts.mac
        ? { back: KeyMod.WinCtrl | KeyCode.Minus, forward: KeyMod.WinCtrl | KeyMod.Shift | KeyCode.Minus }
        : { back: KeyMod.Alt | KeyCode.LeftArrow, forward: KeyMod.Alt | KeyCode.RightArrow };
    const flag = editFlag(editor);
    return [
        flag.sub,
        editor.addAction({ id: "sqa.navigateBack", label: opts.labels.back, keybindings: [keys.back], run: () => opts.back() }),
        editor.addAction({ id: "sqa.navigateForward", label: opts.labels.forward, keybindings: [keys.forward], run: () => opts.forward() }),
        editor.onDidChangeCursorPosition((e) => {
            if (!opts.active() || e.source === "restoreState") return;
            opts.record(flag.editing() || e.source === "model" ? "track" : "auto");
        }),
    ];
}
