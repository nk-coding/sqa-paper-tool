/**
 * Where the cards of the review margin go (pure, so it is tested without a browser). Owner: R5.
 *
 * Every card wants to sit at the top of its anchor's line (`anchor`, in document pixels).
 * Cards may not overlap: without a focused card each one is pushed down below the one before
 * it (a connector then joins it to its line). A focused card sits exactly at its line; the
 * cards before it move up out of its way and the ones after it move down. Nothing goes above
 * `minTop`: when the cards before the focused one do not fit above it, the whole run is
 * pushed down again and the focused card ends as close to its line as the space allows.
 */

export interface MarginItem {
    id: string;
    /** Top of the anchor's line. */
    anchor: number;
    /** Measured card height. */
    height: number;
}

export interface MarginPlacement {
    id: string;
    anchor: number;
    top: number;
    height: number;
    /** The card is not level with its line: draw a connector. */
    displaced: boolean;
}

export interface MarginLayoutOptions {
    focus?: string | null;
    /** Space between two cards. */
    gap?: number;
    minTop?: number;
    /** Below this offset from its line a card counts as level with it. */
    tolerance?: number;
}

/** Stable document order: by line, then by id (so equal lines never swap between renders). */
function ordered(items: readonly MarginItem[]): MarginItem[] {
    return [...items].sort((a, b) => a.anchor - b.anchor || (a.id < b.id ? -1 : a.id > b.id ? 1 : 0));
}

function pushDown(items: readonly MarginItem[], tops: number[], from: number, gap: number, to = items.length): void {
    for (let i = from; i < to; i++) {
        const below = i === 0 ? -Infinity : tops[i - 1] + items[i - 1].height + gap;
        tops[i] = Math.max(tops[i], below);
    }
}

function pushUp(items: readonly MarginItem[], tops: number[], to: number, gap: number): void {
    for (let i = to - 1; i >= 0; i--) tops[i] = Math.min(tops[i], tops[i + 1] - items[i].height - gap);
}

/** Card tops for `items` (any order); returned in document order. */
export function layoutMargin(items: readonly MarginItem[], opts: MarginLayoutOptions = {}): MarginPlacement[] {
    const { focus = null, gap = 8, minTop = 0, tolerance = 2 } = opts;
    const list = ordered(items);
    const tops = list.map((it) => Math.max(minTop, it.anchor));
    const f = focus == null ? -1 : list.findIndex((it) => it.id === focus);
    if (f < 0) {
        pushDown(list, tops, 0, gap);
    } else {
        pushDown(list, tops, 0, gap, f);
        pushDown(list, tops, f + 1, gap);
        pushUp(list, tops, f, gap);
        if (tops.length && tops[0] < minTop) {
            tops[0] = minTop;
            pushDown(list, tops, 1, gap);
        }
    }
    return list.map((it, i) => ({
        id: it.id,
        anchor: it.anchor,
        top: tops[i],
        height: it.height,
        displaced: Math.abs(tops[i] - it.anchor) > tolerance,
    }));
}

/** Lowest card bottom (0 without cards): how far the margin reaches below the document top. */
export function marginExtent(placed: readonly MarginPlacement[]): number {
    return placed.reduce((m, p) => Math.max(m, p.top + p.height), 0);
}
