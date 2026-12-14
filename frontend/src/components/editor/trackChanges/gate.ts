/**
 * The gate between Monaco and the shared Y.Text while track changes is on
 * (docs/develop/track-changes.md).
 *
 * y-monaco forwards every model change to the Y.Text. The gate replaces that forwarding: while not
 * tracking it forwards exactly as y-monaco does; while tracking it forwards nothing, hands the edit
 * (in accepted-text offsets) to `capture` and puts the model back to the Y.Text, so the text others
 * see — and git, history and the compiled PDF — never holds unaccepted text. Remote updates keep
 * flowing into the model through y-monaco's own observer (its mutex tells them apart).
 *
 * An edit is handled in a microtask after Monaco's command finished (Monaco is still computing the
 * cursor while the change event runs). During IME composition the model keeps the composed text and
 * the whole composition is taken as one edit when it ends.
 */
import type * as Monaco from "monaco-editor";
import type { MonacoBinding } from "y-monaco";
import type * as Y from "yjs";
import { replaceInText } from "@/lib/collab/replaceInText";
import { diffEdit, type Edit } from "@/lib/trackChanges/fold";

/** The y-monaco 0.1.6 internals the gate takes over (the forwarding listener and the mutex). */
interface BindingInternals {
    mux: (f: () => void) => void;
    _monacoChangeHandler: Monaco.IDisposable;
}

export interface GateHooks {
    tracking(): boolean;
    /** Edits of one user action in accepted-text offsets; `caretBefore` = the caret before it. */
    capture(edits: Edit[], caretBefore: number | null): void;
}

type Model = Monaco.editor.ITextModel;
type ContentChange = Monaco.editor.IModelContentChangedEvent;

/**
 * What y-monaco does with a model change: apply it to the Y.Text, right to left, in one transaction;
 * replacements keep the anchors on their edges covering them (`replaceInText`).
 */
function forward(ytext: Y.Text, origin: unknown, e: ContentChange): void {
    ytext.doc!.transact(() => {
        [...e.changes].sort((a, b) => b.rangeOffset - a.rangeOffset).forEach((c) => {
            replaceInText(ytext, { start: c.rangeOffset, end: c.rangeOffset + c.rangeLength, text: c.text });
        });
    }, origin);
}

/** Put the model back to `target` with one minimal edit (decorations and cursors outside it stay). */
export function resetModel(model: Model, target: string): void {
    const current = model.getValue();
    if (current === target) return;
    const d = diffEdit(current, target);
    const a = model.getPositionAt(d.start);
    const b = model.getPositionAt(d.end);
    model.applyEdits([{ range: { startLineNumber: a.lineNumber, startColumn: a.column, endLineNumber: b.lineNumber, endColumn: b.column }, text: d.text }]);
}

export function trackingGate(
    binding: MonacoBinding, model: Model, ytext: Y.Text, editor: Monaco.editor.IStandaloneCodeEditor, hooks: GateHooks,
): Monaco.IDisposable {
    const inner = binding as unknown as BindingInternals;
    let reverting = false;
    let inSync = true;
    let composing = false;
    let scheduled = false;
    let edits: Edit[] = [];
    let caret: number | null = null;
    let caretBefore: number | null = null;
    /** A change made while y-monaco applies a remote update (its mutex is taken). */
    const remote = () => {
        let free = false;
        inner.mux(() => void (free = true));
        return !free;
    };

    const flush = () => {
        scheduled = false;
        if (inSync || composing) return;
        const accepted = ytext.toString();
        const captured = edits.length ? edits : [diffEdit(accepted, model.getValue())];
        const before = caretBefore;
        edits = [];
        reverting = true;
        try {
            resetModel(model, accepted);
        } finally {
            reverting = false;
            inSync = true;
        }
        hooks.capture(captured.filter((x) => x.start !== x.end || x.text), before);
    };
    const schedule = () => {
        if (scheduled) return;
        scheduled = true;
        queueMicrotask(flush);
    };

    const onChange = (e: ContentChange) => {
        if (reverting) return;
        if (!hooks.tracking() && inSync) return inner.mux(() => forward(ytext, binding, e));
        if (remote()) return;
        if (inSync && !composing) {
            edits = e.changes.map((c) => ({ start: c.rangeOffset, end: c.rangeOffset + c.rangeLength, text: c.text }));
            caretBefore = caret;
        } else edits = []; // a second change before the flush, or a composition: diff the texts instead
        inSync = false;
        if (!composing) schedule();
    };

    inner._monacoChangeHandler.dispose();
    const listeners = [
        model.onDidChangeContent(onChange),
        editor.onDidChangeCursorPosition((e) => void (!reverting && (caret = model.getOffsetAt(e.position)))),
        editor.onDidCompositionStart(() => void (composing = true)),
        editor.onDidCompositionEnd(() => {
            composing = false;
            if (!inSync) schedule();
        }),
    ];
    const handle: Monaco.IDisposable = { dispose: () => listeners.forEach((l) => l.dispose()) };
    // binding.destroy() disposes this one instead of y-monaco's own listener.
    inner._monacoChangeHandler = handle;
    return handle;
}
