/**
 * Apply one replacement to a Y.Text so that anchors keep covering it — the browser twin of
 * `sqa_papers.ydocs.text.apply_edits` (docs/develop/anchors.md, "Edits at an anchor's edge").
 *
 * Anchors stick to their first and last character (`relpos.ts`). A plain delete-then-insert puts the
 * new text before the deleted characters (Yjs), so a start that stuck to a replaced first character
 * would move past the replacement. Instead the characters old and new share at their ends are left
 * alone, and the new text goes right after the first replaced character before the old ones are
 * deleted: it then lies after a start stuck to the first replaced character and before an end stuck
 * to the last one. One replaced character cannot serve both edges: it keeps the start when the word
 * goes on after it (`w` → `W` in `we`), else the end (`2` → `3` in `70.2`).
 * Offsets are UTF-16 (Monaco model and Y.Text agree); a surrogate pair is never split.
 */
import type * as Y from "yjs";

const isHigh = (c: number) => c >= 0xd800 && c <= 0xdbff;
const isLow = (c: number) => c >= 0xdc00 && c <= 0xdfff;
const WORD = /[\p{L}\p{N}]/u;

export interface Replacement {
    start: number;
    end: number;
    text: string;
}

/** The replacement without the characters old and new share at their ends. */
export function trimReplacement(current: string, r: Replacement): Replacement {
    const old = current.slice(r.start, r.end);
    const max = Math.min(old.length, r.text.length);
    let head = 0;
    while (head < max && old[head] === r.text[head]) head++;
    if (head > 0 && isHigh(old.charCodeAt(head - 1))) head--;
    let tail = 0;
    while (tail < max - head && old[old.length - 1 - tail] === r.text[r.text.length - 1 - tail]) tail++;
    if (tail > 0 && isLow(old.charCodeAt(old.length - tail))) tail--;
    return { start: r.start + head, end: r.end - tail, text: r.text.slice(head, r.text.length - tail) };
}

/** Where the new text of a trimmed replacement goes: at `start` or after the first replaced character. */
export function replacementSplit(current: string, r: Replacement): number {
    if (!r.text || r.end === r.start) return r.start;
    const first = isHigh(current.charCodeAt(r.start)) ? 2 : 1;
    if (r.end - r.start > first) return r.start + first;
    const next = String.fromCodePoint(current.codePointAt(r.end) ?? 32);
    return r.end < current.length && WORD.test(next) ? r.start + first : r.start;
}

/** Replace `[start, end)` of `ytext` by `text` (call inside a transaction for one update). */
export function replaceInText(ytext: Y.Text, r: Replacement): void {
    if (!r.text || r.end === r.start) { // plain typing or deleting: nothing to keep
        if (r.end > r.start) ytext.delete(r.start, r.end - r.start);
        if (r.text) ytext.insert(r.start, r.text);
        return;
    }
    const current = ytext.toString();
    const t = trimReplacement(current, r);
    const split = replacementSplit(current, t);
    if (t.text) ytext.insert(split, t.text);
    if (t.end > split) ytext.delete(split + t.text.length, t.end - split);
    if (split > t.start) ytext.delete(t.start, split - t.start);
}
