/**
 * The end of a text layer, from pdf.js's TextLayerBuilder (Apache-2.0, © Mozilla Foundation; its
 * `.endOfContent`): while the reader drags a selection, a box under the text covers the whole
 * layer, so a pointer over blank page — a margin, the space between paragraphs — lands on that
 * unselectable box and the selection ends at the nearest text. Without it the pointer lands on
 * the layer itself, which the browser reads as "after its last span": the selection jumped to
 * the end of the page. Firefox and Chromium ≥ 148 need nothing more (pdf.js moves the box next
 * to the selection's end only for older Chromium).
 */
import type { Ref } from "vue";
import { useEventListener } from "@vueuse/core";

export const END_OF_CONTENT = "endOfContent";
const SELECTING = "selecting";

/** Mark `layer` as being selected from while a pointer pressed in it is down. */
export function useTextLayerSelecting(layer: Ref<HTMLElement | null>): { appendEnd: () => void } {
    const stop = () => layer.value?.classList.remove(SELECTING);
    useEventListener(layer, "pointerdown", () => layer.value?.classList.add(SELECTING), { passive: true });
    useEventListener(document, "pointerup", stop, { passive: true });
    useEventListener(window, "blur", stop);
    return {
        /** After a render filled the layer with its spans: the end box goes last. */
        appendEnd() {
            const end = document.createElement("div");
            end.className = END_OF_CONTENT;
            layer.value?.append(end);
        },
    };
}
