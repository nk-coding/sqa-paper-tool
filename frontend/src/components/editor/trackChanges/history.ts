/**
 * Undo/redo of tracked typing: snapshots of the own tracked changes, one per burst of keystrokes.
 * Restoring a snapshot keeps the server ids the changes got meanwhile; a change that was withdrawn
 * in between comes back as a new one. Pure.
 */
import type { Entry } from "./entries";

/** Keystrokes closer than this share one undo step. */
export const UNDO_GAP_MS = 700;
const UNDO_DEPTH = 200;

export function undoHistory() {
    const undo: Entry[][] = [];
    const redo: Entry[][] = [];
    let last = -Infinity;
    const copy = (entries: readonly Entry[]) => entries.map((e) => ({ ...e }));
    return {
        /** Before an edit at `now`: a new step unless the previous edit was a moment ago. */
        remember(entries: readonly Entry[], now: number): void {
            if (now - last > UNDO_GAP_MS) {
                undo.push(copy(entries));
                if (undo.length > UNDO_DEPTH) undo.shift();
                redo.length = 0;
            }
            last = now;
        },
        /** The state to go back (`back`) or forward to, or null. */
        step(entries: readonly Entry[], back: boolean): Entry[] | null {
            const [from, to] = back ? [undo, redo] : [redo, undo];
            const snap = from.pop();
            if (!snap) return null;
            to.push(copy(entries));
            last = -Infinity;
            return snap;
        },
    };
}

/** A snapshot made current: every entry is saved again, with the id it has now unless withdrawn. */
export function restoreEntries(snap: readonly Entry[], current: readonly Entry[], withdrawn: (id: string) => boolean): { entries: Entry[]; removed: Entry[] } {
    const ids = new Map(current.filter((e) => e.id).map((e) => [e.key, e.id]));
    const entries = snap.map((e) => {
        const id = ids.get(e.key) ?? e.id;
        return { ...e, id: id && !withdrawn(id) ? id : null, dirty: true };
    });
    const kept = new Set(entries.map((e) => e.key));
    return { entries, removed: current.filter((e) => !kept.has(e.key)) };
}
