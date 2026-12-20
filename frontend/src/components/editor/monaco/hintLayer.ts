/**
 * Monaco's small hints (the tooltips of the find widget's buttons, of toggles and action bars) are
 * "managed hovers": Monaco's hover service puts them into `ILayoutService.getContainer()`, which in
 * the standalone editor is the editor's own host. That host clips (`overflow-hidden`, it fills a
 * sheet), so a hint above a button at the editor's top edge was cut off and laid over the buttons:
 * the pointer then left the button for the hint, the hint closed, the button got the pointer back
 * and the hint opened again — a flicker loop.
 *
 * Here the layout service hands out one unclipped, fixed layer on <body> instead. Monaco positions
 * its context views relative to wherever they sit (ContextView measures its own origin), so the
 * coordinates stay right. The layer is a `monaco-component`, so Monaco's theme variables reach the
 * hints; monaco.css draws them like the app's tooltips (inverted, small, rounded) and lets the
 * pointer pass through them. setup.ts applies it to Monaco's layout service once per page.
 */
import { zVar } from "@/lib/layers";

export const HINT_LAYER_CLASS = "sqa-monaco-hints";

let layer: HTMLElement | null = null;

/** The layer Monaco's hints render into (created on first use). */
export function hintLayer(doc: Document = document): HTMLElement {
    if (layer?.isConnected) return layer;
    layer = doc.createElement("div");
    layer.className = `monaco-component ${HINT_LAYER_CLASS}`;
    layer.style.zIndex = zVar("tooltip");
    doc.body.append(layer);
    return layer;
}

export interface LayoutLike {
    getContainer(window: Window): HTMLElement;
}

/** Point `getContainer` of a layout service at the hint layer (in place; the service is a singleton). */
export function liftHints(layout: LayoutLike, target: () => HTMLElement = hintLayer): void {
    layout.getContainer = () => target();
}
