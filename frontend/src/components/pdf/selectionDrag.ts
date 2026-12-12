import type { Ref } from "vue";
import { useEventListener } from "@vueuse/core";
import { cleanPdfSelection } from "./selection";

/**
 * MIME type a selection dragged out of the PDF carries, next to `text/plain`.
 * The payload is a JSON `ContextItem` ({kind, page_from, page_to, text}) — a
 * drop target (the chat composer) can read it and call `addContext(item)`.
 */
export const CONTEXT_DRAG_MIME = "application/x-gutachten-context";

/** A passage out of the text layer, located: the pages it spans. */
export interface SelectedPassage {
    pageFrom: number;
    pageTo: number;
    text: string;
}

/** Where a selection sits — or null for a place that must not travel as a quote. */
export type ResolvePassage = (range: Range) => { pageFrom: number; pageTo: number } | null;

/**
 * A selection in the page column, dragged out as a quote. Served, the drag
 * carries the passage AND its pages (as {@link CONTEXT_DRAG_MIME}); unserved the
 * browser would carry only `text/plain`.
 */
export function useSelectionDrag(
    container: Ref<HTMLElement | null>,
    resolve: ResolvePassage,
    onDrag: (event: DragEvent, passage: SelectedPassage) => void,
): void {
    useEventListener(document, "dragstart", (event: DragEvent) => {
        if (startsInsideDraggable(event.target)) return;
        const passage = passageOfSelection(container.value, window.getSelection(), resolve);
        if (passage) onDrag(event, passage);
    });
}

/** The four answers a drag needs from the DOM `Selection`. */
export interface LiveSelection {
    isCollapsed: boolean;
    rangeCount: number;
    getRangeAt(index: number): Range;
    toString(): string;
}

/** A drag that starts inside an element that declares itself draggable is left alone. */
export function startsInsideDraggable(target: EventTarget | null): boolean {
    const from = target as Element | null;
    return Boolean(from?.closest?.("[draggable='true']"));
}

/** The quotable passage under the live selection, or null. */
export function passageOfSelection(
    host: Pick<Node, "contains"> | null,
    selection: LiveSelection | null,
    resolve: ResolvePassage,
): SelectedPassage | null {
    if (!host || !selection) return null;
    if (selection.isCollapsed || selection.rangeCount === 0) return null;
    const range = selection.getRangeAt(0);
    if (!host.contains(range.commonAncestorContainer)) return null;
    const text = selection.toString();
    if (!text.trim()) return null;
    const source = resolve(range);
    return source ? { ...source, text: cleanPdfSelection(text) } : null;
}
