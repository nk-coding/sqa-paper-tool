/**
 * The own tracked changes of one open file (docs/develop/track-changes.md): folds what the gate
 * captures into them (lib/trackChanges/fold.ts), shows them at once through the annotations store's
 * local layer, saves them shortly after (sync.ts), keeps the caret after the text being typed, and
 * has its own undo/redo while tracking (the Y undo stack has nothing of tracked typing).
 *
 * Changes saved earlier (another tab, a reload) are adopted from the store's list, so typing next to
 * them grows them; one that someone accepted, rejected or that went stale is dropped.
 */
import type * as Monaco from "monaco-editor";
import { effectScope, watch } from "vue";
import type { ContributionArgs } from "@/components/editor/monaco/types";
import { relRange } from "@/components/editor/annotations/editor/rel";
import { personId } from "@/lib/annotations/display";
import type { useAnnotationsStore } from "@/lib/annotations/store";
import type { Suggestion } from "@/lib/annotations/types";
import { decodeRel, encodeRel } from "@/lib/collab/relpos";
import { foldEdits, type Edit } from "@/lib/trackChanges/fold";
import type * as Y from "yjs";
import { adoptSuggestion, applyFold, entrySuggestion, resolveEntries, type Entry } from "./entries";
import { restoreEntries, undoHistory } from "./history";
import { syncPass, syncQueue, type SyncState } from "./sync";

type Store = ReturnType<typeof useAnnotationsStore>;

export interface Tracker extends Monaco.IDisposable {
    capture(edits: Edit[], caretBefore: number | null): void;
    undo(): void;
    redo(): void;
}

/** Offsets ⇄ Yjs sticky positions of one file's text. */
function positions(ytext: Y.Text) {
    return {
        decode: (b64: string) => (ytext.doc ? decodeRel(ytext.doc, b64) : null),
        encode: (from: number, to: number) => {
            try {
                return { start: encodeRel(ytext, from, 0), end: encodeRel(ytext, to, -1) };
            } catch {
                return null;
            }
        },
    };
}

/** The own change the caret sits at the end of (its text is drawn before the caret), if any. */
function caretOf(editor: Monaco.editor.IStandaloneCodeEditor, entries: readonly Entry[]): string | null {
    const sel = editor.getSelection();
    const model = editor.getModel();
    if (!sel || !sel.isEmpty() || !model) return null;
    const at = model.getOffsetAt(sel.getStartPosition());
    return entries.find((e) => e.text && e.to === at)?.key ?? null;
}

export function changeTracker(args: ContributionArgs, store: Store, me: () => string | null): Tracker {
    const { editor, model, file, ytext } = args;
    const st: SyncState = { entries: [], withdraw: new Set(), hidden: new Set() };
    const history = undoHistory();
    const pos = positions(ytext);
    let caretKey: string | null = null;
    let quiet = false;
    let keys = 0;

    function publish(): void {
        const author = me();
        caretKey = caretOf(editor, st.entries);
        editor.getDomNode()?.classList.toggle("track-caret-ghost", caretKey !== null);
        if (!author) return;
        const text = ytext.toString();
        const entries: Suggestion[] = st.entries.map((e) =>
            entrySuggestion(e, file.id, file.path, text.slice(e.from, e.to), author, e.key === caretKey));
        const resolve = (id: string) => st.entries.find((x) => x.key === id || x.id === id)?.id ?? null;
        store.setLocal(file.id, { entries, hidden: [...st.hidden] }, { flush: () => queue.run(), resolve });
    }

    // Taken now: the last save runs after the tab closed, when the store may be detached.
    const api = store.api().suggestions;
    const queue = syncQueue(() => syncPass(st, {
        api: () => api,
        range: (e) => relRange(ytext, file.id, e.from, e.to),
        changed: publish,
        error: (m) => void (store.error = m),
    }));

    /** New entries (vanished ones with an id are withdrawn), the caret moved there, shown, saved soon. */
    function replaceEntries({ entries, removed }: { entries: Entry[]; removed: Entry[] }, caret: number | null): void {
        for (const r of removed.filter((x) => x.id)) {
            st.withdraw.add(r.id!);
            st.hidden.add(r.id!);
        }
        st.entries = entries;
        quiet = true;
        try {
            if (caret !== null) editor.setPosition(model.getPositionAt(Math.min(ytext.length, caret)));
        } finally {
            quiet = false;
        }
        publish();
        queue.soon();
    }

    function capture(edits: Edit[], caretBefore: number | null): void {
        if (!edits.length) return;
        history.remember(st.entries, Date.now());
        const text = ytext.toString();
        st.entries = resolveEntries(st.entries, pos.decode, text.length);
        const folded = foldEdits(st.entries, edits, {
            length: text.length, slice: (a, b) => text.slice(a, b), newKey: () => `local:${file.id}:${++keys}:${Date.now()}`, caretBefore,
        });
        replaceEntries(applyFold(st.entries, folded, pos.encode, new Date().toISOString()), folded.caret);
    }

    function step(back: boolean): void {
        const snap = history.step(st.entries, back);
        if (!snap) return;
        const next = restoreEntries(snap, st.entries, (id) => st.withdraw.has(id) || st.hidden.has(id));
        const last = next.entries.find((e) => e.text) ?? next.entries[next.entries.length - 1];
        replaceEntries(next, last ? last.to : null);
    }

    const stop = watchServer(store, file.id, me, st, publish);
    const cursor = editor.onDidChangeCursorSelection(() => !quiet && caretOf(editor, st.entries) !== caretKey && publish());
    const offEvent = args.ctx.onEvent("suggestions", (e) => {
        const id = String(e.data.suggestion_id ?? "");
        if (e.data.status === "pending" || !st.entries.some((x) => x.id === id)) return;
        st.entries = st.entries.filter((x) => x.id !== id);
        publish();
    });
    return {
        capture,
        undo: () => step(true),
        redo: () => step(false),
        dispose() {
            stop();
            cursor.dispose();
            offEvent();
            void queue.run().finally(() => store.setLocal(file.id, null));
            editor.getDomNode()?.classList.remove("track-caret-ghost");
        },
    };
}

/** Adopt own tracked changes of this file the server lists and the editor does not hold yet; forget
 *  hidden ids the server no longer lists. */
function watchServer(store: Store, fileId: string, me: () => string | null, st: SyncState, publish: () => void): () => void {
    const scope = effectScope(true);
    scope.run(() => watch(() => store.remote, (list) => {
        const author = me();
        const known = new Set(st.entries.map((e) => e.id));
        const fresh = list.filter((s) => s.tracked && s.status === "pending" && s.anchor.file_id === fileId && s.anchor.state !== "orphaned"
            && personId(s.created_by) === author && !known.has(s.id) && !st.hidden.has(s.id) && !st.withdraw.has(s.id));
        const listed = new Set(list.map((s) => s.id));
        for (const id of [...st.hidden]) if (!listed.has(id) && !st.withdraw.has(id)) st.hidden.delete(id);
        if (!fresh.length) return;
        st.entries = [...st.entries, ...fresh.map(adoptSuggestion)];
        publish();
    }, { immediate: true }));
    return () => scope.stop();
}
