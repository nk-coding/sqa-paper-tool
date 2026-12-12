/**
 * Project presence from the `presence` project event: one entry per open document
 * connection (`{key, name, color, file_id}`), grouped into one avatar per person with
 * the files they have open. This browser's own connections are in the list too; one
 * entry per file it has open under its own name is taken out (a second tab of the
 * same person stays visible).
 */
import type { PresenceEntry } from "./types";

export interface PresenceUser {
    name: string;
    color: string;
    /** File ids (deleted files left out). */
    files: string[];
}

const FALLBACK_COLOR = "#64748b";

/** Remove this browser's own connections: one entry per own open file, matched by name. */
function withoutSelf(entries: PresenceEntry[], selfName: string, ownFiles: string[]): PresenceEntry[] {
    const own = new Map<string, number>();
    for (const f of ownFiles) own.set(f, (own.get(f) ?? 0) + 1);
    return entries.filter((e) => {
        const left = e.file_id ? own.get(e.file_id) ?? 0 : 0;
        if (e.name !== selfName || !left) return true;
        own.set(e.file_id as string, left - 1);
        return false;
    });
}

export function groupPresence(entries: PresenceEntry[], selfName: string, ownFiles: string[]): PresenceUser[] {
    const byName = new Map<string, PresenceUser>();
    for (const e of withoutSelf(entries, selfName, ownFiles)) {
        if (!e.name) continue;
        const user = byName.get(e.name) ?? { name: e.name, color: e.color || FALLBACK_COLOR, files: [] };
        if (e.file_id && !user.files.includes(e.file_id)) user.files.push(e.file_id);
        byName.set(e.name, user);
    }
    return [...byName.values()].sort((a, b) => a.name.localeCompare(b.name));
}

/** The entries of a `presence` event's data, or null when it does not have that shape. */
export function presenceEntries(data: Record<string, unknown>): PresenceEntry[] | null {
    if (!Array.isArray(data.users)) return null;
    return data.users
        .filter((u): u is Record<string, unknown> => !!u && typeof u === "object")
        .map((u) => ({
            key: String(u.key ?? ""),
            name: typeof u.name === "string" ? u.name : "",
            color: typeof u.color === "string" ? u.color : "",
            file_id: typeof u.file_id === "string" ? u.file_id : null,
        }));
}
