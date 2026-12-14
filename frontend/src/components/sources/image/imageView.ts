/**
 * Zoom and pan of the image viewer as plain numbers: a point of the image (original pixels) appears
 * on screen at `image * scale + (x, y)`, relative to the viewport's top-left corner.
 */
import type { Box } from "@/lib/sources/viewSelectors";

export interface View {
    scale: number;
    x: number;
    y: number;
}

export const MAX_SCALE = 32;
const PAD = 12;

/** The smallest scale the viewer allows: a tenth of the fit, never more than 1. */
export function minScale(fit: number): number {
    return Math.min(1, fit / 10);
}

/** The image (or the box of it) centred in the viewport, as large as fits (never beyond `cap`). */
export function fitView(viewW: number, viewH: number, box: Box, cap = Number.POSITIVE_INFINITY): View {
    const w = Math.max(1, box.x1 - box.x0);
    const h = Math.max(1, box.y1 - box.y0);
    const scale = Math.min(cap, Math.max(1e-3, Math.min((viewW - 2 * PAD) / w, (viewH - 2 * PAD) / h)));
    return { scale, x: viewW / 2 - (box.x0 + w / 2) * scale, y: viewH / 2 - (box.y0 + h / 2) * scale };
}

/** The view zoomed by `factor` around the screen point (`px`, `py`), the scale kept in bounds. */
export function zoomAt(view: View, factor: number, px: number, py: number, min: number): View {
    const scale = Math.min(MAX_SCALE, Math.max(min, view.scale * factor));
    const k = scale / view.scale;
    return { scale, x: px - (px - view.x) * k, y: py - (py - view.y) * k };
}

/** The image point under the screen point (`px`, `py`). */
export function toImage(view: View, px: number, py: number): { x: number; y: number } {
    return { x: (px - view.x) / view.scale, y: (py - view.y) / view.scale };
}

/** A box of the image on screen (CSS pixels of the viewport). */
export function toScreen(view: View, box: Box): { left: number; top: number; width: number; height: number } {
    return { left: box.x0 * view.scale + view.x, top: box.y0 * view.scale + view.y, width: (box.x1 - box.x0) * view.scale, height: (box.y1 - box.y0) * view.scale };
}

/**
 * Where focus mode starts: the cited box with a margin, at most 8× and never smaller than the whole
 * image fitted; no box: the whole image.
 */
export function frameView(viewW: number, viewH: number, width: number, height: number, box: Box | null): View {
    const whole = fitView(viewW, viewH, { x0: 0, y0: 0, x1: width, y1: height });
    if (!box) return whole;
    const mx = (box.x1 - box.x0) * 0.4;
    const my = (box.y1 - box.y0) * 0.4;
    const framed = fitView(viewW, viewH, { x0: box.x0 - mx, y0: box.y0 - my, x1: box.x1 + mx, y1: box.y1 + my }, 8);
    return framed.scale > whole.scale ? framed : whole;
}
