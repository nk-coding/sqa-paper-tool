/**
 * State of the review margin beside the editor (Overleaf-style rail of comment, claim and
 * suggestion cards). Owner: R5.
 *
 * - `reviewMargin.open` is remembered per project in localStorage. Closed by default; it opens
 *   by itself the first time a file with items (comments, claims, suggestions) is shown in the
 *   project (`autoOpen`), never for a file without any. Once opened or closed — by that, the
 *   toolbar toggle, focusing an annotation or starting a draft — the choice is remembered and
 *   nothing opens it automatically again.
 * - `filter` / `showResolved` are the margin's chips (session only, reset per project). The filter is
 *   the set of kinds shown; it starts with comments and suggestions (`DEFAULT_MARGIN_FILTER`):
 *   claims and their evidence show once chosen, or when a claim gets focus (`reveal`).
 * - `countsFor` gives the per-file numbers for the toggle's badge (and, narrowed to the group filter,
 *   for the margin's own chips); `documentCounts` the whole document's, for the PDF layout (ADR 5).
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
    /** All items of the file (the toggle's badge). */
    total: number;
}

/** localStorage key prefix (`sqa-papers-` convention of lib/storageKeys.ts). */
export const MARGIN_KEY_PREFIX = "sqa-papers-review-margin-";

function storage(): Storage | null {
    try {
        return typeof localStorage === "undefined" ? null : localStorage;
    } catch {
        return null;
    }
}

/** The remembered choice of the project: true/false, or null when nothing was decided yet. */
function load(projectId: string): boolean | null {
    const raw = storage()?.getItem(MARGIN_KEY_PREFIX + projectId);
    return raw == null ? null : raw === "1";
}

interface MarginState {
    projectId: string | null;
    open: boolean;
    filter: MarginFilter;
    /** The validation-group filter: only that group's claims (null: no group filter). */
    group: string | null;
    showResolved: boolean;
    /** Nothing remembered for this project yet: the first file with items opens the margin. */
    undecided: boolean;
    /** Use the margin of this project (loads its remembered open state). Idempotent. */
    bind(projectId: string): void;
    setOpen(open: boolean): void;
    toggle(): void;
    /** Open the margin if this project never decided and the shown file has `items` > 0. */
    autoOpen(items: number): void;
    /** Make sure `kind` is shown (an item of it got focus), keeping the other chosen kinds. */
    reveal(kind: AnnotKind): void;
}

export const reviewMargin: MarginState = reactive({
    projectId: null as string | null,
    open: false,
    filter: DEFAULT_MARGIN_FILTER,
    group: null as string | null,
    showResolved: false,
    undecided: true,
    bind(projectId: string) {
        if (reviewMargin.projectId === projectId) return;
        reviewMargin.projectId = projectId;
        const remembered = load(projectId);
        reviewMargin.open = remembered ?? false;
        reviewMargin.undecided = remembered == null;
        reviewMargin.filter = DEFAULT_MARGIN_FILTER;
        reviewMargin.group = null;
        reviewMargin.showResolved = false;
    },
    setOpen(open: boolean) {
        reviewMargin.open = open;
        reviewMargin.undecided = false;
        if (reviewMargin.projectId) storage()?.setItem(MARGIN_KEY_PREFIX + reviewMargin.projectId, open ? "1" : "0");
    },
    toggle() {
        reviewMargin.setOpen(!reviewMargin.open);
    },
    autoOpen(items: number) {
        if (reviewMargin.undecided && items > 0 && reviewMargin.projectId) reviewMargin.setOpen(true);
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
