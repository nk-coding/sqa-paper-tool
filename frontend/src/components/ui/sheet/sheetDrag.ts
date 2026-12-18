/**
 * Swiping a bottom sheet down (ui/sheet, ADR 7 §2): the sheet follows the finger downwards only, and
 * a release closes it when it was pulled far enough (a quarter of its height, at most 160 px) or
 * flicked (faster than 0.5 px/ms); otherwise it springs back. Pure: the sheet feeds it pointer events.
 */

/** Pulled at least this share of the sheet's height (capped by `CLOSE_PX`) closes it. */
export const CLOSE_SHARE = 0.25;
export const CLOSE_PX = 160;
/** A flick downward this fast (px/ms) closes it whatever the distance. */
export const FLICK_SPEED = 0.5;
/** Movement below this (px) is a tap, not a drag. */
export const DRAG_SLOP = 6;

export interface DragSample {
    y: number;
    t: number;
}

/** How far the sheet is shown pulled down for a finger at `y` that went down at `start` (never up). */
export function pulled(start: number, y: number): number {
    return Math.max(0, y - start);
}

/** Whether a release closes the sheet: `last` two samples give the speed, `height` the sheet's. */
export function closesOnRelease(distance: number, height: number, prev: DragSample, last: DragSample): boolean {
    const dt = last.t - prev.t;
    const speed = dt > 0 ? (last.y - prev.y) / dt : 0;
    if (distance > DRAG_SLOP && speed > FLICK_SPEED) return true;
    return distance >= Math.min(CLOSE_PX, height * CLOSE_SHARE);
}
