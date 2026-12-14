/**
 * Coalescing of tracked typing (docs/develop/track-changes.md). Pure: offsets only, no editor.
 *
 * With track changes on, the editor's text stays the accepted text; every edit the user makes is
 * folded into their own pending changes instead. A change replaces `[from, to)` of the accepted
 * text by `text` (empty range = insertion, empty text = deletion) and is drawn as the struck range
 * followed by its text (the "ghost", injected after `to`). The caret of a change sits after its
 * ghost, so:
 *
 * - typing where a change ends (`to`) appends to its ghost — one change per passage, not per key;
 * - typing right before a pure deletion turns it into a replacement;
 * - Backspace at the end of a ghost takes characters off the ghost (then off the text before);
 * - deleting next to or across own changes merges them into one struck range; a ghost strictly
 *   inside a replaced selection is dropped, the others keep their order;
 * - deleting inside an own struck range moves past it (Delete at its start extends it to the
 *   right, Backspace at its end to the left), since that text is already deleted;
 * - a change that no longer changes anything (empty, or text equal to what it replaces) vanishes.
 *
 * Offsets are those of the accepted text, so an edit with several ranges (multi-cursor) folds range
 * by range in any order.
 */

/** An own pending change over the accepted text. `key` stays the same while it grows. */
export interface Change {
    key: string;
    from: number;
    to: number;
    text: string;
}

/** One edit the user made, in accepted-text offsets: replace `[start, end)` by `text`. */
export interface Edit {
    start: number;
    end: number;
    text: string;
}

export interface FoldContext {
    /** Length of the accepted text. */
    length: number;
    /** The accepted text of `[from, to)`. */
    slice(from: number, to: number): string;
    /** A fresh key for a new change. */
    newKey(): string;
    /** Where the caret was before the edit (tells Delete from Backspace), if known. */
    caretBefore?: number | null;
}

export interface Folded {
    changes: Change[];
    /** Where the caret belongs now (accepted-text offset); null: leave it. */
    caret: number | null;
}

const byPosition = (a: Change, b: Change) => a.from - b.from || a.to - b.to;

/** Drop changes that change nothing; keep document order. */
function tidy(changes: Change[], ctx: FoldContext): Change[] {
    return changes.filter((c) => !(c.from === c.to && !c.text) && c.text !== ctx.slice(c.from, c.to)).sort(byPosition);
}

const swap = (changes: readonly Change[], old: Change, next: Change) => changes.map((c) => (c === old ? next : c));

/** Backspace at the end of a ghost: the ghost shrinks; past its start the struck range grows left.
 *  Not when the deleted range reaches another own change (a selection across changes merges). */
function trimGhost(changes: readonly Change[], e: Edit): Folded | null {
    if (e.text || e.start >= e.end) return null;
    const c = changes.find((x) => x.text && x.to === e.end);
    if (!c || changes.some((x) => x !== c && x.from < e.end && e.start <= x.to)) return null;
    const left = c.text.length - (e.end - e.start);
    const next = left >= 0 ? { ...c, text: c.text.slice(0, left) } : { ...c, text: "", from: Math.max(0, c.from + left) };
    return { changes: swap(changes, c, next), caret: left >= 0 ? next.to : next.from };
}

/** Deleting text that is already struck: move past it instead. */
function pastStruck(changes: readonly Change[], e: Edit, ctx: FoldContext): Folded | null {
    if (e.text || e.start >= e.end) return null;
    const c = changes.find((x) => x.from < x.to && x.from <= e.start && e.end <= x.to);
    if (!c) return null;
    const k = e.end - e.start;
    if (e.start === c.from) return merge(changes.filter((x) => x !== c), { start: c.from, end: Math.min(ctx.length, c.to + k), text: "" }, c, ctx, "end");
    if (e.end === c.to) return merge(changes.filter((x) => x !== c), { start: Math.max(0, c.from - k), end: c.to, text: "" }, c, ctx, "start");
    return { changes: [...changes], caret: ctx.caretBefore ?? null };
}

/** Typing: at the end of a change, before a pure deletion, or a new insertion. */
function insert(changes: readonly Change[], e: Edit, ctx: FoldContext): Folded {
    const ending = changes.filter((x) => x.to === e.start).sort(byPosition).pop();
    if (ending) {
        const next = { ...ending, text: ending.text + e.text };
        return { changes: swap(changes, ending, next), caret: next.to };
    }
    const deletion = changes.find((x) => x.from === e.start && x.from < x.to && !x.text);
    if (deletion) {
        const next = { ...deletion, text: e.text };
        return { changes: swap(changes, deletion, next), caret: next.to };
    }
    return { changes: [...changes, { key: ctx.newKey(), from: e.start, to: e.start, text: e.text }], caret: e.start };
}

/**
 * The edit's range joined with every own change it overlaps or touches. Ghosts strictly inside the
 * range are replaced; the others stay before or after the typed text. `seed` lends its key (and its
 * ghost) when the range was derived from it; `side` says where the caret goes for a deletion.
 */
function merge(changes: readonly Change[], e: Edit, seed: Change | null, ctx: FoldContext, side?: "start" | "end"): Folded {
    const hit = changes.filter((c) => c.from <= e.end && e.start <= c.to);
    const all = seed ? [seed, ...hit].sort(byPosition) : hit;
    const kept = all.filter((c) => !(e.start < c.to && c.to < e.end) || c === seed);
    const before = kept.filter((c) => c.to <= e.start || c === seed).map((c) => c.text).join("");
    const after = kept.filter((c) => c.to > e.start && c !== seed).map((c) => c.text).join("");
    const from = Math.min(e.start, ...all.map((c) => c.from));
    const to = Math.max(e.end, ...all.map((c) => c.to));
    const merged: Change = { key: seed?.key ?? all[0]?.key ?? ctx.newKey(), from, to, text: before + e.text + after };
    const rest = changes.filter((c) => !hit.includes(c));
    const forward = side === "end" || (side === undefined && ctx.caretBefore === e.start);
    const caret = merged.text ? merged.to : forward ? merged.to : merged.from;
    return { changes: [...rest, merged], caret };
}

/** Fold one edit into the own changes. */
export function foldEdit(changes: readonly Change[], e: Edit, ctx: FoldContext): Folded {
    if (e.start === e.end && !e.text) return { changes: [...changes], caret: null };
    const folded = trimGhost(changes, e)
        ?? pastStruck(changes, e, ctx)
        ?? (e.start === e.end ? insert(changes, e, ctx) : merge(changes, e, null, ctx));
    return { changes: tidy(folded.changes, ctx), caret: folded.caret };
}

/** Fold every range of one editor change (all in the same accepted-text offsets). */
export function foldEdits(changes: readonly Change[], edits: readonly Edit[], ctx: FoldContext): Folded {
    let out: Folded = { changes: [...changes], caret: null };
    for (const e of [...edits].sort((a, b) => b.start - a.start)) {
        const next = foldEdit(out.changes, e, ctx);
        out = { changes: next.changes, caret: edits.length === 1 ? next.caret : null };
    }
    return out;
}

/** The single edit that turns `before` into `after` (common prefix and suffix kept). */
export function diffEdit(before: string, after: string): Edit {
    let p = 0;
    const max = Math.min(before.length, after.length);
    while (p < max && before.charCodeAt(p) === after.charCodeAt(p)) p++;
    let q = 0;
    while (q < max - p && before.charCodeAt(before.length - 1 - q) === after.charCodeAt(after.length - 1 - q)) q++;
    return { start: p, end: before.length - q, text: after.slice(p, after.length - q) };
}
