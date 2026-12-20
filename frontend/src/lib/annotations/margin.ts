/**
 * State of the review list: the Review panel of the project rail (ADR 11) on desktop, the Review tab on
 * a phone (ADR 7). Owner: R5.
 *
 * - `reviewMargin.open` says whether the Review panel is the side panel on screen. The project shell
 *   owns that (the rail's section and the side panel's open state, both remembered like every other
 *   panel's): it registers an `opener`, and `setOpen` / `toggle` go through it. Without one (the phone,
 *   tests) `setOpen` only sets the flag. Nothing opens the panel by itself: only a click on an item
 *   (Ctrl/Cmd+click on a highlight, its gutter dot, a PDF mark, the hover card's link), a draft or a
 *   deep link does.
 * - `filter` / `showResolved` are the list's chips (session only, reset per project). The filter is
 *   the set of kinds shown; it starts with comments and suggestions (`DEFAULT_MARGIN_FILTER`):
 *   claims and their evidence show once chosen, or when a claim gets focus (`reveal`).
 * - `countsFor` gives one file's numbers, `documentCounts` the whole document's (the chips of the
 *   *This file* and *Document* scopes).
 */
import { reactive } from "vue";
import { inScope } from "./groups";
import type { AnnotationData, AnnotKind } from "./ranges";

/** The kinds of item the margin shows (a set, as chips toggle independently). */
export type MarginFilter = readonly AnnotKind[];

/** Every kind, in chip order. */
export const ALL_MARGIN_KINDS: MarginFilter = ["thread", "claim", "suggestion"];
/** What a project starts with: what waits for someone. Claims (and their evidence) only when chosen. */
export const DEFAULT_MARGIN_FILTER: MarginFilter = ["thread", "suggestion"];

/** `filter` with `kind` switched on or off, in chip order; never empty (the last kind stays on). */
export function toggledFilter(filter: MarginFilter, kind: AnnotKind): MarginFilter {
    const on = filter.includes(kind) ? filter.filter((k) => k !== kind) : [...filter, kind];
    return on.length ? ALL_MARGIN_KINDS.filter((k) => on.includes(k)) : filter;
}

/** Every kind is shown. */
export const showsAll = (filter: MarginFilter) => ALL_MARGIN_KINDS.every((k) => filter.includes(k));

export interface MarginCounts {
    comments: number;
    claims: number;
    suggestions: number;
    /** What waits for someone: open comments and pending suggestions. */
    pending: number;
    /** All items of the file. */
    total: number;
}

interface MarginState {
    projectId: string | null;
    open: boolean;
    filter: MarginFilter;
    /** The validation-group filter: only that group's claims (null: no group filter). */
    group: string | null;
    showResolved: boolean;
    /** Opens or closes the Review panel (the project shell's; may return its navigation); null: none registered. */
    opener: ((open: boolean) => unknown) | null;
    /** Use the list of this project (resets its chips). Idempotent. */
    bind(projectId: string): void;
    /** Register the shell's opener; returns its removal. */
    attach(opener: (open: boolean) => unknown): () => void;
    /** Resolves once the shell has opened or closed it (a route change may be on its way). */
    setOpen(open: boolean): Promise<void>;
    toggle(): void;
    /** Make sure `kind` is shown (an item of it got focus), keeping the other chosen kinds. */
    reveal(kind: AnnotKind): void;
}

export const reviewMargin: MarginState = reactive({
    projectId: null as string | null,
    open: false,
    filter: DEFAULT_MARGIN_FILTER,
    group: null as string | null,
    showResolved: false,
    opener: null as ((open: boolean) => unknown) | null,
    bind(projectId: string) {
        if (reviewMargin.projectId === projectId) return;
        reviewMargin.projectId = projectId;
        reviewMargin.filter = DEFAULT_MARGIN_FILTER;
        reviewMargin.group = null;
        reviewMargin.showResolved = false;
    },
    attach(opener: (open: boolean) => unknown) {
        reviewMargin.opener = opener;
        return () => {
            if (reviewMargin.opener === opener) reviewMargin.opener = null;
        };
    },
    async setOpen(open: boolean) {
        if (reviewMargin.opener) await reviewMargin.opener(open);
        else reviewMargin.open = open;
    },
    toggle() {
        void reviewMargin.setOpen(!reviewMargin.open);
    },
    reveal(kind: AnnotKind) {
        if (!reviewMargin.filter.includes(kind)) reviewMargin.filter = toggledFilter(reviewMargin.filter, kind);
    },
});

/** Numbers of one file: unresolved threads, claims, pending suggestions. With a validation `group` (the
 *  margin's group filter) only that group's claims count, as only they are shown. */
export function countsFor(data: AnnotationData, fileId: string | null | undefined, group: string | null = null): MarginCounts {
    return countsWhere(data, (a) => !!fileId && a.file_id === fileId, group);
}

/** The same for the whole document: what the PDF layout's rail shows (ADR 5 §3). */
export function documentCounts(data: AnnotationData, group: string | null = null): MarginCounts {
    return countsWhere(data, (a) => !!a.file_id, group);
}

function countsWhere(data: AnnotationData, here: (a: { file_id: string | null }) => boolean, group: string | null): MarginCounts {
    const comments = group ? 0 : data.threads.filter((t) => !t.resolved_at && here(t.anchor)).length;
    const claims = data.claims.filter((c) => here(c.anchor) && (!group || inScope(c, group))).length;
    const suggestions = group ? 0 : data.suggestions.filter((s) => s.status === "pending" && here(s.anchor)).length;
    return { comments, claims, suggestions, pending: comments + suggestions, total: comments + claims + suggestions };
}

/** Threads whose replies the reader folded away in the margin (session only; replies show by
 *  default). Kept outside the cards, as a card leaves the DOM when it scrolls far out of view. */
export const foldedThreads: Set<string> = reactive(new Set<string>());
