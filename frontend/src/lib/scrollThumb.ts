/**
 * Geometry and eligibility for the app's drawn scrollbars.
 *
 * The OS bar is hidden on every element (index.css). Boxes that are a reka
 * ScrollArea, or that carry their own {@link ScrollThumb} (textareas, the PDF
 * reader), draw their bar themselves; every other box that scrolls gets the
 * same bar from the one {@link ScrollThumbLayer} mounted in App.vue — so a
 * plain `overflow-auto` div or a popover list need
 * nothing at their call site.
 */

/** Track thickness: `w-2.5`, like the reka ScrollBar. */
export const TRACK_PX = 10;
/** The track's `p-px`, both ends: the thumb travels inside it. */
export const TRACK_INSET_PX = 2;
/** Below this the thumb would be a dot with no grip. Same floor as reka's. */
export const MIN_THUMB_PX = 24;

export interface ThumbGeometry {
    /** Thumb length along the axis, px. */
    size: number;
    /** Thumb offset from the track start, px. */
    pos: number;
    /** How far the thumb can move, px. */
    travel: number;
    /** How far the box can scroll, px. */
    scrollable: number;
}

/** Thumb for a box `viewport` px long showing `content` px, scrolled by `offset`. */
export function thumbGeometry(viewport: number, content: number, offset: number): ThumbGeometry {
    const track = Math.max(0, viewport - TRACK_INSET_PX);
    const scrollable = Math.max(0, content - viewport);
    const size =
        content > 0
            ? Math.min(track, Math.max(MIN_THUMB_PX, (viewport / content) * track))
            : Math.min(track, MIN_THUMB_PX);
    const travel = Math.max(0, track - size);
    const ratio = scrollable > 0 ? Math.min(1, Math.max(0, offset / scrollable)) : 0;
    return { size, pos: ratio * travel, travel, scrollable };
}

const SCROLLING = new Set(["auto", "scroll", "overlay"]);

export interface ScrollAxes {
    x: boolean;
    y: boolean;
}

/**
 * Which axes of `el` the layer draws a bar for, or null for none. Opted out:
 * reka viewports (their ScrollArea draws the bar), boxes with a sibling
 * `[data-slot=scroll-thumb]` (their own ScrollThumb), and `scrollbar-none`
 * boxes (tab strips, the rail: scroll without any bar, on purpose).
 */
export function scrollAxes(el: Element): ScrollAxes | null {
    if (!(el instanceof HTMLElement)) return null;
    const style = getComputedStyle(el);
    const y = SCROLLING.has(style.overflowY) && el.scrollHeight - el.clientHeight > 1;
    const x = SCROLLING.has(style.overflowX) && el.scrollWidth - el.clientWidth > 1;
    if (!x && !y) return null;
    if (el.hasAttribute("data-reka-scroll-area-viewport")) return null;
    if (el.classList.contains("scrollbar-none")) return null;
    if (el.parentElement?.querySelector(':scope > [data-slot="scroll-thumb"]')) return null;
    return { x, y };
}
