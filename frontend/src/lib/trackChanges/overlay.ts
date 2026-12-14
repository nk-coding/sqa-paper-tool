/**
 * The browser's own tracked changes over the server's suggestion list. Pure.
 *
 * While its author types, a tracked change lives in the editor first (lib/trackChanges/fold.ts) and
 * reaches the server a moment later; a reload of the list in between would show an older version.
 * So every open editor publishes its own changes as a layer: they replace the server's rows with the
 * same id, new ones (not saved yet) are added, and ids it withdrew are hidden until the server
 * agrees.
 */
import type { Suggestion } from "@/lib/annotations/types";

export interface LocalLayer {
    entries: readonly Suggestion[];
    hidden: readonly string[];
}

export function mergeLocal(server: readonly Suggestion[], layers: Iterable<LocalLayer>): Suggestion[] {
    const own = new Map<string, Suggestion>();
    const hidden = new Set<string>();
    for (const layer of layers) {
        for (const s of layer.entries) own.set(s.id, s);
        for (const id of layer.hidden) hidden.add(id);
    }
    if (!own.size && !hidden.size) return server as Suggestion[];
    const out = server.filter((s) => !hidden.has(s.id)).map((s) => own.get(s.id) ?? s);
    const listed = new Set(server.map((s) => s.id));
    for (const s of own.values()) if (!listed.has(s.id) && !hidden.has(s.id)) out.push(s);
    return out;
}

/** Number of author colours (`annot-tone-a<n>` in the annotation stylesheet). */
export const AUTHOR_TONES = 5;

/** A stable colour per author: the project agent 0, people by a hash of their id. */
export function authorTone(s: Pick<Suggestion, "author_kind" | "created_by">): number {
    if (s.author_kind === "agent") return 0;
    const id = typeof s.created_by === "string" ? s.created_by : (s.created_by?.id ?? "");
    let h = 0;
    for (let i = 0; i < id.length; i++) h = (h * 31 + id.charCodeAt(i)) >>> 0;
    return id ? 1 + (h % (AUTHOR_TONES - 1)) : 0;
}
