/**
 * The Claims area's narrowing beside its review filter (docs/guide/verifying-claims.md): the checker's
 * status of a claim and the file it is in. Both apply to the loaded queue; a needs-evidence mark has no
 * checker status, so a status filter leaves it out.
 */
import { statusCounts } from "./status";
import type { ClaimStatus, ScanSite, VerifyItem } from "./types";

export interface ClaimRefine {
    /** The checker's status (null: any). */
    status: ClaimStatus | null;
    /** A file id (null: every file). */
    file: string | null;
}

export const isRefined = (r: ClaimRefine): boolean => !!(r.status || r.file);

export function matchesRefine(item: VerifyItem, r: ClaimRefine): boolean {
    if (r.file && item.anchor.file_id !== r.file) return false;
    return !r.status || (item.type === "claim" && item.status === r.status);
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

/** Claims per checker status among `items` (all statuses present). */
export const checkerCounts = (items: readonly VerifyItem[]): Record<ClaimStatus, number> =>
    statusCounts(items.flatMap((i) => (i.type === "claim" ? [i] : [])));
