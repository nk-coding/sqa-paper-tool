/**
 * The Review tab's list (ADR 7 §3): every review item of the document, filtered by **Comments &
 * suggestions** (the default, what waits for someone — the margin's default filter), **Claims** or
 * **All**, and by "open only" (resolved threads hidden; on by default), in reading order: by file,
 * then by place in it. Items whose passage is gone come last in their file. Pure.
 */
import { reactive } from "vue";
import { ALL_MARGIN_KINDS, DEFAULT_MARGIN_FILTER, type MarginFilter } from "@/lib/annotations/margin";
import { documentEntries, type MarginEntry } from "@/lib/annotations/marginEntries";
import type { AnnotationData } from "@/lib/annotations/ranges";

export type ReviewFilter = "pending" | "claims" | "all";
export const REVIEW_FILTERS: readonly ReviewFilter[] = ["pending", "claims", "all"];

export const FILTER_KINDS: Record<ReviewFilter, MarginFilter> = {
    pending: DEFAULT_MARGIN_FILTER,
    claims: ["claim"],
    all: ALL_MARGIN_KINDS,
};

/** The tab's choices, kept while switching tabs and reset per project. */
export const reviewTab = reactive({ projectId: null as string | null, filter: "pending" as ReviewFilter, openOnly: true });

export function bindReviewTab(projectId: string): void {
    if (reviewTab.projectId === projectId) return;
    Object.assign(reviewTab, { projectId, filter: "pending", openOnly: true });
}

/** The listed items in reading order (`pathOf` names an item's file). */
export function reviewRows(data: AnnotationData, filter: ReviewFilter, openOnly: boolean, pathOf: (fileId: string | null) => string): MarginEntry[] {
    const { placed, orphaned } = documentEntries(data, FILTER_KINDS[filter], !openOnly);
    const lost = new Set(orphaned.map((e) => e.key));
    const key = (e: MarginEntry) => [pathOf(e.item.anchor.file_id), lost.has(e.key) ? 1 : 0, e.item.anchor.start] as const;
    return [...placed, ...orphaned].sort((x, y) => {
        const [pa, la, sa] = key(x);
        const [pb, lb, sb] = key(y);
        return pa.localeCompare(pb) || la - lb || sa - sb;
    });
}
