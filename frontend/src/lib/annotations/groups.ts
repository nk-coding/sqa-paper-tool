/**
 * Validation groups (ADR 2, docs/guide/verifying-claims.md#validation-groups): the pure logic of
 * the Verify view's group switch and "group by group" rows, the margin's group chips and the
 * sign-off pill. A claim is in at most one group (`group_id`, null = ungrouped); unsupported
 * statements are never in a group.
 */
import { markerLook } from "./review";
import type { Claim, GroupProgress, SignoffStatus, ValidationGroup, VerifyItem } from "./types";

/** The group switch: every item, one group (its id) or the ungrouped ones. */
export const ALL_GROUPS = "all";
export const UNGROUPED = "none";

export function groupOf(item: VerifyItem | Claim): string | null {
    return "type" in item && item.type === "statement" ? null : ((item as Claim).group_id ?? null);
}

/** Whether `item` is listed under the switch `scope` (`all`, a group id or `none`). */
export function inScope(item: VerifyItem | Claim, scope: string): boolean {
    if (scope === ALL_GROUPS) return true;
    const gid = groupOf(item);
    return scope === UNGROUPED ? gid === null : gid === scope;
}

/** A group switch's label for `scope`, with live progress (a select's trigger renders it itself). */
export function scopeLabel(scope: string, groups: readonly ValidationGroup[], t: (key: string) => string): string {
    if (scope === UNGROUPED) return t("annotations.groups.ungrouped");
    const g = groups.find((x) => x.id === scope);
    return g ? `${g.name} (${g.progress.verified}/${g.progress.total})` : t("annotations.groups.all");
}

export type QueueRow =
    | { kind: "group"; id: string; group: ValidationGroup | null; count: number; collapsed: boolean }
    | { kind: "item"; id: string; item: VerifyItem };

export const headerId = (groupId: string | null) => `group:${groupId ?? UNGROUPED}`;

/** One header row per group in the project's order (then "Ungrouped", if it has items) with the
 *  group's listed items below it, unless the group is collapsed. Items of unknown groups count as ungrouped. */
export function groupedRows(items: readonly VerifyItem[], groups: readonly ValidationGroup[], collapsed: ReadonlySet<string>): QueueRow[] {
    const known = new Set(groups.map((g) => g.id));
    const byGroup = new Map<string | null, VerifyItem[]>();
    for (const item of items) {
        const gid = groupOf(item);
        const key = gid && known.has(gid) ? gid : null;
        byGroup.set(key, [...(byGroup.get(key) ?? []), item]);
    }
    const rows: QueueRow[] = [];
    const add = (gid: string | null, group: ValidationGroup | null) => {
        const listed = byGroup.get(gid) ?? [];
        const id = headerId(gid);
        rows.push({ kind: "group", id, group, count: listed.length, collapsed: collapsed.has(id) });
        if (!collapsed.has(id)) rows.push(...listed.map((item) => ({ kind: "item" as const, id: item.id, item })));
    };
    groups.forEach((g) => add(g.id, g));
    if (byGroup.get(null)?.length) add(null, null);
    return rows;
}

/** The sign-off pill's look: signed like verified, changed like changed, none muted. */
export function signoffLook(status: SignoffStatus) {
    return markerLook(status === "signed" ? "verified" : status === "changed" ? "changed" : "unverified");
}

export function progressPct(p: Pick<GroupProgress, "verified" | "total"> | null | undefined): number {
    return p?.total ? Math.round((p.verified / p.total) * 100) : 0;
}

/** Members that keep a group from its sign-off (the server checks the same: every member verified). */
export function blockingMembers<T extends Pick<Claim, "id" | "group_id" | "review">>(claims: readonly T[], groupId: string): T[] {
    return claims.filter((c) => c.group_id === groupId && c.review?.status !== "verified");
}

/** A person may sign off once the group has a claim and every one is verified. */
export function canSignOff(group: ValidationGroup): boolean {
    return group.progress.total > 0 && group.progress.verified === group.progress.total;
}

/** The 0-based position a group moves to one step up (-1) or down (+1), or null at the ends. */
export function stepPosition(groups: readonly ValidationGroup[], id: string, step: -1 | 1): number | null {
    const at = groups.findIndex((g) => g.id === id);
    const to = at + step;
    return at < 0 || to < 0 || to >= groups.length ? null : to;
}
