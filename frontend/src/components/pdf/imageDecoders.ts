/**
 * The image decoders pdf.js keeps outside its bundle, as WASM files it asks for by name when a document
 * needs one: JBIG2 and CCITT fax (`jbig2.wasm`, what most scanners write) and JPEG 2000 (`openjpeg.wasm`).
 * Without them such an image is left out, and a scanned paper is nothing but blank pages.
 *
 * pdf.js would take a directory (`wasmUrl`) and append the names. Vite's `?url` gives each file a hashed
 * address of its own instead, right in the dev server, under every path prefix and for nginx's caching of
 * `/assets/`; this factory (`getDocument`'s `BinaryDataFactory`) maps the names to them. Loaded with the
 * first image that needs one, not precached (docs/develop/architecture.md, "PDF viewer").
 */
import jbig2 from "pdfjs-dist/wasm/jbig2.wasm?url";
import openjpeg from "pdfjs-dist/wasm/openjpeg.wasm?url";

const DECODERS: Record<string, string> = { "jbig2.wasm": jbig2, "openjpeg.wasm": openjpeg };

export class ImageDecoderFactory {
    async fetch({ filename }: { kind: string; filename: string }): Promise<Uint8Array> {
        const url = DECODERS[filename];
        if (!url) throw new Error(`pdf.js asked for ${filename}, which the app does not ship`);
        const res = await fetch(url);
        if (!res.ok) throw new Error(`Unable to load ${url}: ${res.status}`);
        return new Uint8Array(await res.arrayBuffer());
    }
}
