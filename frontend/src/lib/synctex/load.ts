/**
 * Fetch and parse a build's `output.synctex.gz` in the browser (DecompressionStream).
 * One parse per URL (a build's artifacts never change); the last few are kept.
 */
import { parseSyncTex, type PdfSyncObject } from "./synctexjs";

const cache = new Map<string, Promise<PdfSyncObject>>();
const KEEP = 3;

function isGzip(bytes: Uint8Array): boolean {
    return bytes.length > 2 && bytes[0] === 0x1f && bytes[1] === 0x8b;
}

/** gunzip if the bytes are gzip (a server may also have sent them decoded already). */
export async function gunzipText(bytes: Uint8Array): Promise<string> {
    if (!isGzip(bytes)) return new TextDecoder().decode(bytes);
    const stream = new Blob([bytes as BlobPart]).stream().pipeThrough(new DecompressionStream("gzip"));
    return new Response(stream).text();
}

async function fetchSyncTex(url: string): Promise<PdfSyncObject> {
    const res = await fetch(url, { credentials: "include" });
    if (!res.ok) throw new Error(res.statusText || `HTTP ${res.status}`);
    return parseSyncTex(await gunzipText(new Uint8Array(await res.arrayBuffer())));
}

export function loadSyncTex(url: string): Promise<PdfSyncObject> {
    let p = cache.get(url);
    if (!p) {
        p = fetchSyncTex(url);
        p.catch(() => cache.delete(url));
        cache.set(url, p);
        while (cache.size > KEEP) cache.delete(cache.keys().next().value as string);
    }
    return p;
}
