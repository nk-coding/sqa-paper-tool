/**
 * Which items of a one-line bar show in full, in their compact form or not at all (then in the bar's
 * "…" menu), for the room the bar has. Pure; `components/layout/bar` measures and applies it.
 *
 * Every item has a priority (higher stays longer). Room is made step by step, lowest priority first:
 * an item with a compact form (an icon without its label, a select for a row of tabs) first takes
 * that, then, if it can go (it has a menu form, or it is only information), it leaves the bar. A bar
 * that is short of room takes the next step; one that has room for the width the last step saved
 * takes it back. docs/develop/architecture.md, "Bars that fit".
 */

export type BarItemState = "full" | "compact" | "hidden";

export interface BarItemSpec {
    id: string;
    /** Higher stays longer. */
    priority: number;
    /** Has a compact form. */
    compact: boolean;
    /** May leave the bar (into the "…" menu, or gone when it is only information). */
    hideable: boolean;
}

export interface BarStep {
    id: string;
    to: Exclude<BarItemState, "full">;
}

/** The steps that make room, in order: lowest priority first (ties: later in the bar first), each
 *  item compact before hidden. */
export function barSteps(items: readonly BarItemSpec[]): BarStep[] {
    const order = items.map((item, i) => ({ item, i })).sort((a, b) => a.item.priority - b.item.priority || b.i - a.i);
    return order.flatMap(({ item }) => [
        ...(item.compact ? [{ id: item.id, to: "compact" as const }] : []),
        ...(item.hideable ? [{ id: item.id, to: "hidden" as const }] : []),
    ]);
}

/** Each item's state after the first `level` steps. */
export function statesAt(items: readonly BarItemSpec[], level: number): Record<string, BarItemState> {
    const out: Record<string, BarItemState> = Object.fromEntries(items.map((i) => [i.id, "full" as BarItemState]));
    for (const step of barSteps(items).slice(0, level)) out[step.id] = step.to;
    return out;
}

/** Below a pixel nobody sees a difference; it keeps rounding from flipping a step back and forth. */
const SLACK = 1;

/**
 * The next level: one step more while the bar's content (`need`, px) is wider than its room, one
 * back when the room also holds what the last step saved (`saved[level - 1]`, px; unknown: never).
 */
export function nextLevel(level: number, steps: number, need: number, room: number, saved: readonly (number | undefined)[]): number {
    if (need > room + SLACK) return Math.min(level + 1, steps);
    const last = level > 0 ? saved[level - 1] : undefined;
    if (last !== undefined && need + last <= room - SLACK) return level - 1;
    return Math.min(level, steps);
}
