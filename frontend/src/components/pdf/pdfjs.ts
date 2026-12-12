/**
 * pdf.js, with its worker as a separate file served by Vite (`?url`): pdf.js
 * rasterises off the main thread, and a worker started from a real URL is what
 * keeps a 200-page thesis from freezing the page.
 *
 * Loaded on first use, not with the page: the library is the largest part of the
 * project shell's first load, and most visits open no PDF at all
 * (docs/develop/deployment.md, "Caching and the service worker").
 *
 * The WASM image decoders (JBIG2, JPEG 2000, ICC) are not wired up: they are a
 * DIRECTORY pdf.js appends file names to (`wasmUrl`), which a `?url` import
 * cannot provide. Theses are born-digital PDFs; a scanned appendix with JBIG2
 * images would log a decoder warning and render that image blank.
 */
import type * as Pdfjs from "pdfjs-dist";

let lib: typeof Pdfjs | null = null;
let pending: Promise<typeof Pdfjs> | null = null;

/** pdf.js itself, loaded once (with its worker configured). */
export function loadPdfjs(): Promise<typeof Pdfjs> {
    pending ??= Promise.all([import("pdfjs-dist"), import("pdfjs-dist/build/pdf.worker.min.mjs?url")]).then(
        ([mod, worker]) => {
            mod.GlobalWorkerOptions.workerSrc = worker.default;
            return (lib = mod);
        },
        (err) => {
            pending = null; // a failed chunk load may succeed on the next try
            throw err;
        },
    );
    return pending;
}

/** pdf.js once a document exists: whoever holds a `PDFDocumentProxy` has loaded it. */
export function loadedPdfjs(): typeof Pdfjs {
    if (!lib) throw new Error("pdf.js is not loaded yet");
    return lib;
}

export type { PDFDocumentProxy, PDFPageProxy, PageViewport, RenderTask, TextLayer } from "pdfjs-dist";
