/**
 * What a column beside the PDF's pages needs from the viewer (PdfViewer's exposed `geometry`): page
 * tops in the scroller's content, the zoom, the scroller, whether a document is laid out, and a
 * reveal of a spot. The editor's review rail in the PDF layout uses it (ADR 5).
 */
import type { Ref } from "vue";

export interface PdfViewerGeometry {
    /** Top of every page in the scroller's content (px); `tops[n - 1]` is page n's. */
    tops: Readonly<Ref<Float64Array>>;
    /** Pixels per PDF point. */
    scale: Readonly<Ref<number>>;
    scroller: Readonly<Ref<HTMLElement | null>>;
    /** A document is loaded and laid out. */
    ready: Readonly<Ref<boolean>>;
    /** Bring `top`..`bottom` (px in the scroller's content) into view, once per `key`. */
    reveal(key: string, top: number, bottom: number): void;
}
