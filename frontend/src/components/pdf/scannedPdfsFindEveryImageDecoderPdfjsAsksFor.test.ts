// Guard: every WASM image decoder pdf.js's worker names is shipped and answered by our factory, so a
// scanned paper (JBIG2, CCITT fax, JPEG 2000) is not a stack of blank pages. Read from the installed worker:
// an update that renames or adds a decoder fails here. The pixels: e2e "a-scanned-pdf-shows-its-pages".
import { readFileSync } from "node:fs";
import { afterEach, expect, it, vi } from "vitest";
import { ImageDecoderFactory } from "./imageDecoders";

const PDFJS = `${process.cwd()}/node_modules/pdfjs-dist`;
const asked = [...readFileSync(`${PDFJS}/build/pdf.worker.min.mjs`, "utf8").matchAll(/_filename="([^"]+)"/g)].map((m) => m[1]!);

afterEach(() => vi.unstubAllGlobals());

it("the worker's decoders are the ones we know of", () => {
    expect([...new Set(asked)].sort()).toEqual(["jbig2.wasm", "openjpeg.wasm"]);
});

it.each(asked)("%s is fetched from an address of its own", async (filename) => {
    const urls: string[] = [];
    vi.stubGlobal("fetch", async (url: string) => {
        urls.push(url);
        return new Response(readFileSync(`${PDFJS}/wasm/${filename}`));
    });
    const bytes = await new ImageDecoderFactory().fetch({ kind: "wasmUrl", filename });
    expect(urls).toEqual([expect.stringContaining(filename)]);
    expect([...bytes.slice(0, 4)]).toEqual([0, 0x61, 0x73, 0x6d]); // "\0asm"
});

it("a file we do not ship, or one the server lacks, is an error and not an empty decoder", async () => {
    vi.stubGlobal("fetch", async () => new Response("", { status: 404 }));
    const factory = new ImageDecoderFactory();
    await expect(factory.fetch({ kind: "cMapUrl", filename: "x.bcmap" })).rejects.toThrow("x.bcmap");
    await expect(factory.fetch({ kind: "wasmUrl", filename: "jbig2.wasm" })).rejects.toThrow("404");
});
