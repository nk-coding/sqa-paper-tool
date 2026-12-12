/** Small display helpers of the annotation panels. Owner: G. */
import type { Person, Suggestion } from "./types";

/** Display name of an author (user object, bare id or guest). */
export function personName(p: Person | string | null | undefined, guest?: string | null): string {
    if (guest) return guest;
    if (!p) return "";
    if (typeof p === "string") return p;
    return p.display_name || p.username || p.id;
}

/**
 * Who wrote something, for display: a user object's name, the signed-in user for their own
 * bare id, else `fallback` (older payloads carry only an id, which means nothing to a reader).
 */
export function authorLabel(p: Person | string | null | undefined, me: { id: string; name: string } | null, fallback: string): string {
    if (p && typeof p === "object") return personName(p);
    if (typeof p === "string" && me && p === me.id) return me.name;
    return fallback;
}

export function personId(p: Person | string | null | undefined): string | null {
    if (!p) return null;
    return typeof p === "string" ? p : p.id;
}

const UUID = "[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}";
const SUGGESTION_LINK = new RegExp(`suggestions?[:/=#-](${UUID})`, "i");

/** The suggestion an answer link points to (`#suggestion:<id>`, `…/suggestions/<id>`), else null. */
export function suggestionIdFromHref(href: string | null | undefined): string | null {
    const m = href ? SUGGESTION_LINK.exec(decodeURIComponent(href)) : null;
    return m ? m[1].toLowerCase() : null;
}

export interface SuggestionGroup {
    /** `chat:<id>[:<turn>]`, `user:<id>` or `agent`. */
    key: string;
    chatId: string | null;
    items: Suggestion[];
}

function groupKey(s: Suggestion): string {
    if (s.chat_id) return s.turn_id ? `chat:${s.chat_id}:${s.turn_id}` : `chat:${s.chat_id}`;
    const who = personId(s.created_by);
    return s.author_kind === "user" && who ? `user:${who}` : s.author_kind;
}

/** Suggestions grouped by the chat turn (or chat, or author) that proposed them, oldest group first. */
export function groupSuggestions(list: readonly Suggestion[]): SuggestionGroup[] {
    const groups = new Map<string, SuggestionGroup>();
    const sorted = [...list].sort((a, b) => a.created_at.localeCompare(b.created_at));
    for (const s of sorted) {
        const key = groupKey(s);
        const g = groups.get(key) ?? { key, chatId: s.chat_id, items: [] };
        g.items.push(s);
        groups.set(key, g);
    }
    return [...groups.values()];
}

/** Evidence kinds that have an image crop in the paper reader (figures, tables). */
export function hasCrop(kind: string | null | undefined, itemKey?: string): boolean {
    if (kind === "figure" || kind === "table") return true;
    return !kind && !!itemKey && /^(fig|tab):/.test(itemKey);
}

/** `\cite{a,b}` for keys. */
export function citeCommand(keys: readonly string[]): string {
    return `\\cite{${keys.join(",")}}`;
}
