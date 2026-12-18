/**
 * The app's stacking scale, lowest first. The values live in `index.css` (`--z-<layer>`), utilities
 * read them as `z-(--z-<layer>)`; this list names them for code and for the guard that keeps them
 * ordered (`theStackingScaleKeepsTooltipsAndPopoversAboveScrollThumbs.test.ts`).
 *
 * - raised: a part lifted over its siblings inside one component (focused card, row overlay)
 * - sticky: sticky headers of a scroller
 * - scroll-thumb: the drawn scrollbars of page boxes (`ScrollThumbLayer`)
 * - panel: side panels that overlay the content (drawers)
 * - dialog: modal dialogs and their veil
 * - popover: popovers, menus, select lists, floating toolbars
 * - tooltip: hints
 * - toast: notices that outlive the page under them
 */
export const LAYERS = ["raised", "sticky", "scroll-thumb", "panel", "dialog", "popover", "tooltip", "toast"] as const;
export type Layer = (typeof LAYERS)[number];

/** `var(--z-<layer>)`, for a z-index set from code. */
export const zVar = (layer: Layer) => `var(--z-${layer})`;

/** The numeric value of a layer as the document defines it (0 when the stylesheet is missing). */
export function layerZ(layer: Layer, root: Element = document.documentElement): number {
    return Number.parseInt(getComputedStyle(root).getPropertyValue(`--z-${layer}`), 10) || 0;
}

/**
 * The z-index of the scroll thumb of a box whose outermost stacking ancestor has `surface` (null:
 * none, plain page content). Page boxes get the scroll-thumb layer, so every surface that floats
 * over the page (panel, dialog, popover, tooltip) covers their thumbs; a box inside a surface at or
 * above that layer gets its thumb just above the surface (a dialog's list, a select's options).
 */
export function thumbZ(surface: number | null, thumbLayer: number): number {
    return surface == null || surface < thumbLayer ? thumbLayer : surface + 1;
}

/** The z-index of the outermost positioned ancestor of `el` (itself included) that sets one: the
 *  surface the box sits on, as the page sees it. Null when nothing above it sets a z-index. */
export function surfaceZ(el: Element): number | null {
    let found: number | null = null;
    for (let p: Element | null = el; p && p !== document.body; p = p.parentElement) {
        const s = getComputedStyle(p);
        if (s.position !== "static" && s.zIndex !== "auto" && s.zIndex !== "") found = Number.parseInt(s.zIndex, 10);
    }
    return found;
}
