/**
 * Previous / next item of the review margin (header chevrons, Alt+F9 / Shift+Alt+F9 in the editor):
 * the items the margin shows for the file under the current filter (orphaned ones never, resolved
 * comments only while they are shown), in document order, wrapping at both ends. Owner: R5.
 */
import { reviewMargin } from "./margin";
import { marginEntries, type MarginEntry } from "./marginEntries";
import type { AnnotationData } from "./ranges";

/** Entries in document order: by where their text starts now, ties by key. */
export function inDocumentOrder<E extends { key: string }>(entries: readonly E[], posOf: (e: E) => number): E[] {
    return [...entries].sort((a, b) => posOf(a) - posOf(b) || a.key.localeCompare(b.key));
}

/** The entry `step` (±1) away from `currentKey`, wrapping; from nothing (or a hidden item) the first / last. */
export function stepEntry<E extends { key: string }>(ordered: readonly E[], currentKey: string | null, step: 1 | -1): E | null {
    if (!ordered.length) return null;
    const at = ordered.findIndex((e) => e.key === currentKey);
    if (at < 0) return step > 0 ? ordered[0] : ordered[ordered.length - 1];
    return ordered[(at + step + ordered.length) % ordered.length];
}

/** "n / total" of the header: n = 0 while no listed item is selected. */
export function navPosition(ordered: readonly { key: string }[], currentKey: string | null): { n: number; total: number } {
    return { n: ordered.findIndex((e) => e.key === currentKey) + 1, total: ordered.length };
}

/** What stepping needs from the annotations store. */
export interface NavSource extends AnnotationData {
    focus: { id: string } | null;
    liveRange(id: string): { from: number; to: number } | null;
}

/** Where an entry's text starts: the open editor's live range, else the saved anchor. */
export const entryPos = (src: NavSource, e: MarginEntry) => src.liveRange(e.key)?.from ?? e.item.anchor.start;

/** The margin's items of a file in document order (filter and resolved switch as shown). */
export function orderedEntries(src: NavSource, fileId: string | null): MarginEntry[] {
    const { placed } = marginEntries(src, fileId, reviewMargin.filter, reviewMargin.showResolved);
    return inDocumentOrder(placed, (e) => entryPos(src, e));
}
