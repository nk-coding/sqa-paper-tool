/**
 * The own tracked changes of one open file as the editor holds them: a {@link Change} plus its
 * server id (null until saved), its Yjs sticky positions (so it follows other people's edits) and
 * whether the server still has an older version. Pure apart from the encode/decode callbacks.
 */
import type { Change, Folded } from "@/lib/trackChanges/fold";
import type { Anchor, Suggestion } from "@/lib/annotations/types";

export interface Entry extends Change {
    id: string | null;
    rel: { start: string; end: string } | null;
    /** The server lacks the current version. */
    dirty: boolean;
    created_at: string;
}

export type Decode = (b64: string) => number | null;
export type Encode = (from: number, to: number) => { start: string; end: string } | null;

/** The entries at their current offsets (from the sticky positions when they decode). */
export function resolveEntries(entries: readonly Entry[], decode: Decode, length: number): Entry[] {
    return entries.map((e) => {
        if (!e.rel) return e;
        const from = Math.min(length, decode(e.rel.start) ?? e.from);
        const to = Math.max(from, Math.min(length, decode(e.rel.end) ?? e.to));
        return from === e.from && to === e.to ? e : { ...e, from, to };
    });
}

/** Apply a fold: changed or new changes become dirty entries; `removed` = entries that vanished. */
export function applyFold(entries: readonly Entry[], folded: Folded, encode: Encode, now: string): { entries: Entry[]; removed: Entry[] } {
    const byKey = new Map(entries.map((e) => [e.key, e]));
    const next = folded.changes.map((c): Entry => {
        const old = byKey.get(c.key);
        if (old && old.from === c.from && old.to === c.to && old.text === c.text) return old;
        const rel = old && old.from === c.from && old.to === c.to ? old.rel : encode(c.from, c.to);
        return { ...c, id: old?.id ?? null, rel, dirty: true, created_at: old?.created_at ?? now };
    });
    const kept = new Set(next.map((e) => e.key));
    return { entries: next, removed: entries.filter((e) => !kept.has(e.key)) };
}

/** An entry as the suggestion the review margin and the editors show (before the server has it). */
export function entrySuggestion(e: Entry, fileId: string, path: string, quote: string, me: string, caret: boolean): Suggestion {
    const anchor: Anchor = {
        id: "", file_id: fileId, path, start: e.from, end: e.to, quote, state: "ok", confidence: 1,
        rel_start: e.rel?.start ?? null, rel_end: e.rel?.end ?? null,
    };
    return {
        id: e.id ?? e.key, anchor, replacement: e.text, rationale: null, author_kind: "user", chat_id: null,
        created_by: me, tracked: true, status: "pending", created_at: e.created_at, ...(caret ? { caret: true } : {}),
    };
}

/** A saved own tracked change of this file as an entry (adopted after a reload or from another tab). */
export function adoptSuggestion(s: Suggestion): Entry {
    const rel = s.anchor.rel_start && s.anchor.rel_end ? { start: s.anchor.rel_start, end: s.anchor.rel_end } : null;
    return { key: s.id, id: s.id, from: s.anchor.start, to: s.anchor.end, text: s.replacement, rel, dirty: false, created_at: s.created_at };
}
