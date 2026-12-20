/**
 * The Review tab's list (ADR 7 §3): every review item of the document, filtered by **Comments &
 * suggestions** (the default, what waits for someone — the margin's default filter), **Claims** or
 * **All**, and by "open only" (resolved threads hidden; on by default), in reading order: by file,
 * then by place in it. Items whose passage is gone come last in their file. The order is the desktop
 * Review panel's (`lib/annotations/reviewPanel.ts`, `inReadingOrder`). Pure.
 */
import { reactive } from "vue";
import { ALL_MARGIN_KINDS, DEFAULT_MARGIN_FILTER, type MarginFilter } from "@/lib/annotations/margin";
import { documentEntries, type MarginEntry } from "@/lib/annotations/marginEntries";
import type { AnnotationData } from "@/lib/annotations/ranges";
import { inReadingOrder } from "@/lib/annotations/reviewPanel";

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

/** The listed items in reading order (`pathOf` names an item's file, `ranks` the build's file order). */
export function reviewRows(
    data: AnnotationData,
    filter: ReviewFilter,
    openOnly: boolean,
    pathOf: (fileId: string | null) => string,
    ranks?: ReadonlyMap<string, number>,
): MarginEntry[] {
    const { placed, orphaned } = documentEntries(data, FILTER_KINDS[filter], !openOnly);
    return inReadingOrder([...placed, ...orphaned], pathOf, new Set(orphaned.map((e) => e.key)), ranks);
}
