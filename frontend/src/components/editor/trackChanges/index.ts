/**
 * Track changes in one open file (docs/develop/track-changes.md): the gate keeps typing out of the
 * shared text while tracking is on (gate.ts), the tracker turns it into the person's own pending
 * changes (tracker.ts), and undo/redo follow those changes while tracking. Applied by CodeEditor
 * right after y-monaco's binding (the gate takes over its forwarding).
 *
 * Tracking is on when the person or the project switched it on, and always for commenters
 * (lib/trackChanges/mode.ts). Auto-closing brackets and quotes are off while tracking: a pair would
 * land in the change while the caret stays after it.
 */
import type * as Monaco from "monaco-editor";
import { effectScope, watch } from "vue";
import type { MonacoBinding } from "y-monaco";
import type { ContributionArgs } from "@/components/editor/monaco/types";
import type { TrackedUndo } from "@/components/editor/monaco/undo";
import { useAnnotationsStore } from "@/lib/annotations/store";
import { trackMode } from "@/lib/trackChanges/mode";
import { useAuthStore } from "@/stores/auth";
import { trackingGate } from "./gate";
import { changeTracker } from "./tracker";

export { default as TrackChangesToggle } from "./TrackChangesToggle.vue";
export { default as ReviewAllMenu } from "./ReviewAllMenu.vue";

export interface TrackChangesHandle {
    disposables: Monaco.IDisposable[];
    undo: TrackedUndo;
}

const AUTO_PAIRS = ["autoClosingBrackets", "autoClosingQuotes", "autoSurround"] as const;

function pairOptions(editor: Monaco.editor.IStandaloneCodeEditor, tracking: () => boolean): Monaco.IDisposable {
    const scope = effectScope(true);
    scope.run(() => watch(tracking, (on) => {
        const value = on ? "never" : "languageDefined";
        editor.updateOptions(Object.fromEntries(AUTO_PAIRS.map((k) => [k, value])));
    }, { immediate: true }));
    return { dispose: () => scope.stop() };
}

export function trackChanges(args: ContributionArgs, binding: MonacoBinding): TrackChangesHandle {
    const { ctx, file, model, ytext, editor } = args;
    const store = useAnnotationsStore();
    const detach = store.attach(ctx);
    const mode = trackMode(ctx);
    const auth = useAuthStore();
    const me = () => (ctx.shareToken ? null : (auth.me?.id ?? null));
    // Without the editor role nothing ever reaches the shared text from this browser.
    const tracking = () => !file.generated && (mode.state.value.on || !ctx.canEdit.value);
    const tracker = changeTracker(args, store, me);
    const gate = trackingGate(binding, model, ytext, editor, {
        tracking,
        capture: (edits, caret) => void (mode.state.value.available && me() && tracker.capture(edits, caret)),
    });
    return {
        disposables: [gate, pairOptions(editor, tracking), tracker, { dispose: detach }],
        undo: { active: tracking, undo: tracker.undo, redo: tracker.redo },
    };
}
