/**
 * Which items the review margin shows for one file (or, in the PDF layout, the whole document): comment threads (resolved ones only on
 * request), claims and pending suggestions, narrowed by the filter chip; items whose text is
 * gone go to the pinned "orphaned" list instead of a line. A validation group's chip (`group`) shows
 * only that group's claims. Pure. Owner: R5.
 */
import { inScope } from "./groups";
import type { MarginFilter } from "./margin";
import type { AnnotationData, AnnotKind } from "./ranges";
import type { Claim, Suggestion, Thread } from "./types";

export type MarginKind = AnnotKind;

export type MarginEntry =
    | { key: string; kind: "thread"; item: Thread }
    | { key: string; kind: "claim"; item: Claim }
    | { key: string; kind: "suggestion"; item: Suggestion };

const KIND_OF_FILTER: Record<Exclude<MarginFilter, "all">, MarginKind> = {
    comments: "thread",
    claims: "claim",
    suggestions: "suggestion",
};

export function marginEntries(
    data: AnnotationData,
    fileId: string | null | undefined,
    filter: MarginFilter,
    showResolved: boolean,
    group: string | null = null,
): { placed: MarginEntry[]; orphaned: MarginEntry[] } {
    return listed(data, filter, showResolved, group, (e) => !!fileId && e.item.anchor.file_id === fileId);
}

/** The same for the whole document (the PDF layout's rail, ADR 5): the items of every file. Which of
 *  them the PDF shows is the caller's to find out (`pdfPlaces.ts`). */
export function documentEntries(
    data: AnnotationData,
    filter: MarginFilter,
    showResolved: boolean,
    group: string | null = null,
): { placed: MarginEntry[]; orphaned: MarginEntry[] } {
    return listed(data, filter, showResolved, group, (e) => !!e.item.anchor.file_id);
}

function listed(
    data: AnnotationData,
    filter: MarginFilter,
    showResolved: boolean,
    group: string | null,
    where: (e: MarginEntry) => boolean,
): { placed: MarginEntry[]; orphaned: MarginEntry[] } {
    const all: MarginEntry[] = [
        ...data.threads.filter((t) => showResolved || !t.resolved_at).map((item) => ({ key: item.id, kind: "thread" as const, item })),
        ...data.claims.map((item) => ({ key: item.id, kind: "claim" as const, item })),
        ...data.suggestions.filter((s) => s.status === "pending").map((item) => ({ key: item.id, kind: "suggestion" as const, item })),
    ];
    const want = filter === "all" ? null : KIND_OF_FILTER[filter];
    const inGroup = (e: MarginEntry) => !group || (e.kind === "claim" && inScope(e.item, group));
    const mine = all.filter((e) => where(e) && (!want || e.kind === want) && inGroup(e));
    return {
        placed: mine.filter((e) => e.item.anchor.state !== "orphaned"),
        orphaned: mine.filter((e) => e.item.anchor.state === "orphaned"),
    };
}

/** The filter chip that shows `kind` (to switch to when an item of a hidden kind gets focus). */
export function filterShows(filter: MarginFilter, kind: MarginKind): boolean {
    return filter === "all" || KIND_OF_FILTER[filter] === kind;
}
