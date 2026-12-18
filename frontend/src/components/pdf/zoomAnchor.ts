/**
 * Zooming around a point (docs/develop/architecture.md, "Zoom and links"): the place of the document
 * under the pointer (Ctrl+wheel, trackpad or touch pinch) or at the centre of the view (buttons,
 * keys) stays where it is on screen. The place is held as a share of one page's box, so the fixed
 * gaps between pages and the centring of narrow pages in the column do not make it drift. Pure:
 * the viewer measures the boxes and scrolls.
 */

/** A page's box in the scroller's content (px). */
export interface ContentBox {
    left: number;
    top: number;
    width: number;
    height: number;
}

/** A point in the scroller's viewport (px from its top-left corner), or its scroll offsets. */
export interface ViewPoint {
    x: number;
    y: number;
}

/** A place of the document held through a zoom: page `page` at shares `fx`, `fy` of its box, shown at `at`. */
export interface ZoomAnchor {
    page: number;
    fx: number;
    fy: number;
    at: ViewPoint;
}

/** The place under `at` (viewport) on page `page` whose box is `box`, the scroller being at `scroll`. */
export function anchorOn(page: number, box: ContentBox, at: ViewPoint, scroll: ViewPoint): ZoomAnchor {
    return {
        page,
        fx: box.width ? (scroll.x + at.x - box.left) / box.width : 0,
        fy: box.height ? (scroll.y + at.y - box.top) / box.height : 0,
        at,
    };
}

/** The scroll offsets that put the anchor's place back under its viewport point, its page now at `box`. */
export function scrollKeeping(anchor: ZoomAnchor, box: ContentBox): ViewPoint {
    return {
        x: Math.max(0, box.left + anchor.fx * box.width - anchor.at.x),
        y: Math.max(0, box.top + anchor.fy * box.height - anchor.at.y),
    };
}

/** The zoom after a Ctrl+wheel or trackpad pinch step (`deltaY` < 0 zooms in). */
export function wheelZoom(scale: number, deltaY: number): number {
    return scale * Math.exp(-deltaY * 0.01);
}

/** The midpoint of two touches (pinch centre), in client coordinates. */
export function midpoint(a: { clientX: number; clientY: number }, b: { clientX: number; clientY: number }): { x: number; y: number } {
    return { x: (a.clientX + b.clientX) / 2, y: (a.clientY + b.clientY) / 2 };
}
