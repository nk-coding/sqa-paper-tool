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

/** The section "group by group" lists an item under: its group, or null ("Ungrouped", also for items of unknown groups). */
export function sectionOf(item: VerifyItem, known: ReadonlySet<string>): string | null {
    const gid = groupOf(item);
    return gid && known.has(gid) ? gid : null;
}

type Section = { gid: string | null; group: ValidationGroup | null; items: VerifyItem[] };

/** The sections "group by group" shows under the switch `scope`: every group in the project's order, then
 *  "Ungrouped" if it has items; one group alone; or "Ungrouped" alone. */
export function groupSections(items: readonly VerifyItem[], groups: readonly ValidationGroup[], scope: string = ALL_GROUPS): Section[] {
    const known = new Set(groups.map((g) => g.id));
    const byGroup = new Map<string | null, VerifyItem[]>();
    for (const item of items) {
        const key = sectionOf(item, known);
        byGroup.set(key, [...(byGroup.get(key) ?? []), item]);
    }
    const section = (gid: string | null, group: ValidationGroup | null): Section => ({ gid, group, items: byGroup.get(gid) ?? [] });
    if (scope === UNGROUPED) return [section(null, null)];
    const shown = scope === ALL_GROUPS ? groups : groups.filter((g) => g.id === scope);
    const out = shown.map((g) => section(g.id, g));
    return scope === ALL_GROUPS && byGroup.get(null)?.length ? [...out, section(null, null)] : out;
}

/** The items in the order "group by group" lists them (the order the queue walks and counts in). */
export function groupOrder(items: readonly VerifyItem[], groups: readonly ValidationGroup[], scope: string = ALL_GROUPS): VerifyItem[] {
    return groupSections(items, groups, scope).flatMap((s) => s.items);
}

/** One header row per section (groupSections) with its listed items below it, unless it is collapsed. */
export function groupedRows(items: readonly VerifyItem[], groups: readonly ValidationGroup[], collapsed: ReadonlySet<string>, scope: string = ALL_GROUPS): QueueRow[] {
    return groupSections(items, groups, scope).flatMap(({ gid, group, items: listed }) => {
        const id = headerId(gid);
        const head: QueueRow = { kind: "group", id, group, count: listed.length, collapsed: collapsed.has(id) };
        return collapsed.has(id) ? [head] : [head, ...listed.map((item) => ({ kind: "item" as const, id: item.id, item }))];
    });
}

/** The item `step` places from `currentId` in `order`, wrapping, over the items that are not `hidden`
 *  (in a folded group); when every other item is hidden, over all of them. */
export function stepThrough(order: readonly VerifyItem[], currentId: string | null, step: number, hidden: (i: VerifyItem) => boolean): string | null {
    if (!order.length) return null;
    const visible = order.filter((i) => i.id === currentId || !hidden(i));
    const list = visible.length > 1 || order.length === 1 ? visible : order;
    const at = Math.max(0, list.findIndex((i) => i.id === currentId));
    return list[(((at + step) % list.length) + list.length) % list.length].id;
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
