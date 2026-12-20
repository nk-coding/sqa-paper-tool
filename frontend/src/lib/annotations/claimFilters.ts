/**
 * The Claims area's narrowing beside its review filter (docs/guide/verifying-claims.md): the checker's
 * status of a claim (or that it disagrees with the claim: partly or not supported) and the file it is
 * in. Both apply to the loaded queue; a needs-evidence mark has no checker status, so a status filter
 * leaves it out.
 */
import { checkerDisagrees } from "./review";
import { statusCounts } from "./status";
import { CLAIM_STATUSES, type ScanSite, type VerifyItem } from "./types";

/** The checker select's choices: one status, or "disagrees" (the checker doubts the claim). */
export const CHECKER_FILTERS = ["disagrees", ...CLAIM_STATUSES] as const;
export type CheckerFilter = (typeof CHECKER_FILTERS)[number];

export interface ClaimRefine {
    /** The checker's status, or `disagrees` (null: any). */
    status: CheckerFilter | null;
    /** A file id (null: every file). */
    file: string | null;
}

export const isRefined = (r: ClaimRefine): boolean => !!(r.status || r.file);

export function matchesRefine(item: VerifyItem, r: ClaimRefine): boolean {
    if (r.file && item.anchor.file_id !== r.file) return false;
    if (!r.status) return true;
    if (item.type !== "claim") return false;
    return r.status === "disagrees" ? checkerDisagrees(item) : item.status === r.status;
}

/** The files the items (and cite sites) are in, by path, for the file filter; an anchor without its
 *  path takes the project's (`pathOf`), the id only when neither knows it. */
export function itemFiles(
    items: readonly VerifyItem[],
    sites: readonly Pick<ScanSite, "file_id" | "path">[] = [],
    pathOf: (fileId: string) => string | null | undefined = () => null,
): { id: string; path: string }[] {
    const paths = new Map<string, string>();
    for (const i of items) if (i.anchor.file_id) paths.set(i.anchor.file_id, i.anchor.path || pathOf(i.anchor.file_id) || i.anchor.file_id);
    for (const s of sites) paths.set(s.file_id, s.path);
    return [...paths].map(([id, path]) => ({ id, path })).sort((x, y) => x.path.localeCompare(y.path));
}

/** Claims per checker choice among `items` (every status present, and how many the checker doubts). */
export function checkerCounts(items: readonly VerifyItem[]): Record<CheckerFilter, number> {
    const claims = items.flatMap((i) => (i.type === "claim" ? [i] : []));
    return { ...statusCounts(claims), disagrees: claims.filter(checkerDisagrees).length };
}
