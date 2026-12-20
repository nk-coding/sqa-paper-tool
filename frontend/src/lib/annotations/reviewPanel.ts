/**
 * The Review panel of the project rail (ADR 11): what it lists, in which order, grouped how, and what
 * its rail badge counts. Pure apart from the remembered scope. Owner: R5.
 *
 * - **Scope**: *This file* (the active file's items as cards level with their lines, ADR 11 §2a) or
 *   *Document* (every file's items as rows, grouped by file), remembered per project, *This file*
 *   when none. The *PDF* layout has no scope: its cards line up with the PDF (the whole document),
 *   or, while the PDF is in its own window, the document is listed (`reviewMode`).
 * - **Reading order** (shared with the phone's Review tab, `mobile/review/reviewList.ts`): by file in
 *   the order the build typesets them (`fileRanks`, from the build's positions), files it does not
 *   typeset after them by path, then by place in the file; items whose passage is gone come last in
 *   their file.
 * - **Badge**: what needs someone: open comments, pending suggestions and claims whose review needs
 *   work (rejected, changed, orphaned, or the checker disagrees). Unverified claims are the Claims
 *   area's queue, not a call for attention.
 */
import { reactive, shallowRef } from "vue";
import type { BuildPositions } from "@/lib/positions/load";
import type { MarginEntry } from "./marginEntries";
import type { AnnotationData } from "./ranges";
import { markerState, type MarkerState } from "./review";

export type ReviewScope = "document" | "file";

/** localStorage key prefix (`sqa-papers-` convention of lib/storageKeys.ts). */
export const SCOPE_KEY_PREFIX = "sqa-papers-review-scope-";

function storage(): Storage | null {
    try {
        return typeof localStorage === "undefined" ? null : localStorage;
    } catch {
        return null;
    }
}

/** The panel's scope, per project. */
export const reviewScope = reactive({
    projectId: null as string | null,
    scope: "file" as ReviewScope,
});

/** Use the scope remembered for this project (*This file* when none). Idempotent. */
export function bindReviewScope(projectId: string): void {
    if (reviewScope.projectId === projectId) return;
    reviewScope.projectId = projectId;
    reviewScope.scope = storage()?.getItem(SCOPE_KEY_PREFIX + projectId) === "document" ? "document" : "file";
}

export function setReviewScope(scope: ReviewScope): void {
    reviewScope.scope = scope;
    if (reviewScope.projectId) storage()?.setItem(SCOPE_KEY_PREFIX + reviewScope.projectId, scope);
}

/** The scope that applies: the *PDF* layout always shows the whole document. */
export function effectiveScope(scope: ReviewScope, pdfLayout: boolean): ReviewScope {
    return pdfLayout ? "document" : scope;
}

/**
 * How the panel shows its items: cards level with the active file's lines (*This file* beside the
 * editor), cards level with the PDF (the *PDF* layout, the PDF shown here), or rows by file.
 */
export type ReviewMode = "editor" | "pdf" | "list";
export function reviewMode(scope: ReviewScope, pdfLayout: boolean, pdfHere: boolean): ReviewMode {
    if (pdfLayout) return pdfHere ? "pdf" : "list";
    return scope === "file" ? "editor" : "list";
}

/**
 * The items the shown PDF places (by key), set by the PDF pane while it places them: the *PDF*
 * layout's panel pins the others ("not in the PDF"). null: not known (no PDF, nothing placed yet).
 */
export const pdfShows = shallowRef<ReadonlySet<string> | null>(null);

/** Claim states that call for someone (the badge). */
const CLAIM_NEEDS_WORK: readonly MarkerState[] = ["rejected", "changed", "orphaned", "disagrees"];

/** The rail badge's number: open comments, pending suggestions and claims that need work, where `here`. */
export function attentionCount(data: AnnotationData, here: (fileId: string | null) => boolean): number {
    const threads = data.threads.filter((t) => !t.resolved_at && here(t.anchor.file_id)).length;
    const suggestions = data.suggestions.filter((s) => s.status === "pending" && here(s.anchor.file_id)).length;
    const claims = data.claims.filter((c) => here(c.anchor.file_id) && CLAIM_NEEDS_WORK.includes(markerState(c))).length;
    return threads + suggestions + claims;
}

/**
 * The typeset order of the build's files: path → rank by where the file's text first appears in the
 * PDF (page, then height). Files the build did not typeset have no rank.
 */
export function fileRanks(positions: BuildPositions | null): Map<string, number> {
    const first = new Map<string, { page: number; y: number }>();
    for (const s of positions?.status === "ready" ? positions.sentences : []) {
        const seen = first.get(s.path);
        if (!seen || s.pos.page < seen.page || (s.pos.page === seen.page && s.pos.y < seen.y)) first.set(s.path, { page: s.pos.page, y: s.pos.y });
    }
    const sorted = [...first].sort(([, a], [, b]) => a.page - b.page || a.y - b.y);
    return new Map(sorted.map(([path], i) => [path, i]));
}

/** Entries in reading order (`lost`: keys of items whose passage is gone; `ranks`: the typeset order). */
export function inReadingOrder(
    entries: readonly MarginEntry[],
    pathOf: (fileId: string | null) => string,
    lost: ReadonlySet<string> = new Set(),
    ranks: ReadonlyMap<string, number> = new Map(),
): MarginEntry[] {
    const key = (e: MarginEntry) => {
        const path = pathOf(e.item.anchor.file_id);
        return { rank: ranks.get(path) ?? Number.MAX_SAFE_INTEGER, path, lost: lost.has(e.key) ? 1 : 0, start: e.item.anchor.start };
    };
    const keyed = entries.map((e) => ({ e, k: key(e) }));
    keyed.sort(({ k: a }, { k: b }) => a.rank - b.rank || a.path.localeCompare(b.path) || a.lost - b.lost || a.start - b.start);
    return keyed.map(({ e }) => e);
}

export interface FileGroup {
    fileId: string | null;
    path: string;
    entries: MarginEntry[];
}

/** Rows in reading order, cut into one group per file (in the same order). */
export function groupByFile(rows: readonly MarginEntry[], pathOf: (fileId: string | null) => string): FileGroup[] {
    const groups: FileGroup[] = [];
    for (const e of rows) {
        const fileId = e.item.anchor.file_id;
        const last = groups[groups.length - 1];
        if (last && last.fileId === fileId) last.entries.push(e);
        else groups.push({ fileId, path: pathOf(fileId) || e.item.anchor.path || "", entries: [e] });
    }
    return groups;
}
