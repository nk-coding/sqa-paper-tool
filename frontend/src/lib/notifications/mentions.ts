/**
 * @username mentions in comment boxes (ADR 6 §2): what is being typed after `@` (the autocomplete's
 * query), putting a chosen member in, and splitting a saved comment into text and mention pills. The
 * server decides what a mention is (members only); the pills show only the mentions it returned.
 */
export interface MentionPerson {
    id: string;
    username: string;
    display_name: string;
}

/** The pattern of the backend (notify/mentions.py), anchored at a caret. */
const NAME = /(?:^|[^\w@.])@([a-z0-9][a-z0-9._-]*)?$/i;

/** The `@query` that ends at `caret`, if the caret is in one: its start (the `@`) and the text so far. */
export function mentionAt(text: string, caret: number): { start: number; query: string } | null {
    const m = NAME.exec(text.slice(0, caret));
    if (!m) return null;
    const query = m[1] ?? "";
    return { start: caret - query.length - 1, query: query.toLowerCase() };
}

/** `text` with the mention being typed replaced by `@username ` and the caret after it. */
export function insertMention(text: string, at: { start: number; query: string }, username: string): { text: string; caret: number } {
    const end = at.start + 1 + at.query.length;
    const inserted = `@${username} `;
    const rest = text.slice(end).replace(/^\s/, "");
    return { text: text.slice(0, at.start) + inserted + rest, caret: at.start + inserted.length };
}

/** The members whose username or name starts (a word) with the query, at most `limit`. */
export function matchingPeople<P extends MentionPerson>(people: readonly P[], query: string, limit = 6): P[] {
    const q = query.toLowerCase();
    const hit = (p: P) => !q || p.username.toLowerCase().startsWith(q) || p.display_name.toLowerCase().split(/\s+/).some((w) => w.startsWith(q));
    return people.filter(hit).slice(0, limit);
}

export type BodyPart = { text: string } | { person: MentionPerson };

/** The comment body as text runs and mention pills (only the `mentions` the server resolved). */
export function bodyParts(body: string, mentions: readonly MentionPerson[] = []): BodyPart[] {
    if (!mentions.length) return [{ text: body }];
    const byName = new Map(mentions.map((m) => [m.username.toLowerCase(), m]));
    const parts: BodyPart[] = [];
    let last = 0;
    for (const m of body.matchAll(/(?<![\w@.])@([a-z0-9][a-z0-9._-]*)/gi)) {
        const name = m[1].toLowerCase().replace(/[._-]+$/, "");
        const person = byName.get(name);
        if (!person || m.index === undefined) continue;
        if (m.index > last) parts.push({ text: body.slice(last, m.index) });
        parts.push({ person });
        last = m.index + 1 + name.length;
    }
    if (last < body.length) parts.push({ text: body.slice(last) });
    return parts;
}
