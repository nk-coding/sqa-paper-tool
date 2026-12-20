/**
 * Actions of the thread and suggestion cards (claims: ../claimActions.ts). Every action
 * reloads the list it changed. Owner: R5.
 */
import { groupSuggestions } from "@/lib/annotations/display";
import type { MarginEntry } from "@/lib/annotations/marginEntries";
import type { Claim, Suggestion, Thread } from "@/lib/annotations/types";
import type { useAnnotations } from "../useAnnotations";

type Annotations = ReturnType<typeof useAnnotations>;

export function threadHandlers(a: Annotations, th: Thread) {
    const api = () => a.store.api().threads;
    const act = async (fn: () => Promise<unknown>) => {
        await a.run(th.id, fn);
        await a.store.reload("threads");
    };
    return {
        ...a.anchorFixes("thread", th.id, th.anchor),
        reply: (text: string) => act(() => api().reply(th.id, text)),
        resolve: () => act(() => api().resolve(th.id)),
        reopen: () => act(() => api().reopen(th.id)),
        edit: (cid: string, text: string) => act(() => api().edit(th.id, cid, text)),
        remove: (cid: string) => act(() => api().removeComment(th.id, cid)),
    };
}

/** The suggestions proposed together with `s` (same chat turn, chat or author), oldest first. */
export function groupOf(pending: readonly Suggestion[], s: Suggestion): Suggestion[] {
    return groupSuggestions(pending).find((g) => g.items.some((x) => x.id === s.id))?.items ?? [s];
}

export function suggestionHandlers(a: Annotations, s: Suggestion) {
    return {
        ...a.anchorFixes("suggestion", s.id, s.anchor),
        accept: () => void a.run(s.id, () => a.store.decide(s.id, "accept")),
        reject: () => void a.run(s.id, () => a.store.decide(s.id, "reject")),
        /** Accept the group in order; stop at the first failure (e.g. a stale one). */
        acceptGroup: () =>
            void a.run(s.id, async () => {
                for (const x of groupOf(a.store.pending, s)) if (!(await a.store.decide(x.id, "accept"))) break;
            }),
    };
}

/** The handlers of an entry's card, whatever its kind. */
export function entryHandlers(a: Annotations, claims: { handlers: (c: Claim) => Record<string, (...args: never[]) => unknown> }, e: MarginEntry) {
    if (e.kind === "thread") return threadHandlers(a, e.item);
    if (e.kind === "suggestion") return suggestionHandlers(a, e.item);
    return claims.handlers(e.item);
}
