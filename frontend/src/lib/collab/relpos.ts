/**
 * Anchor positions as base64 Yjs RelativePositions — the bytes the server stores in
 * `anchors.rel_start/rel_end` (`sqa_papers.ydocs.positions` reads and writes the same format).
 *
 * assoc 0 (default) sticks to the character right of `index`, -1 to the one left of it:
 * a range [start, end) uses `encodeRel(t, start, 0)` and `encodeRel(t, end, -1)`.
 * Offsets are UTF-16 (JS string / Monaco model) offsets.
 */
import * as Y from "yjs";

export function bytesToBase64(bytes: Uint8Array): string {
    let s = "";
    for (const b of bytes) s += String.fromCharCode(b);
    return btoa(s);
}

export function base64ToBytes(b64: string): Uint8Array {
    const s = atob(b64);
    const out = new Uint8Array(s.length);
    for (let i = 0; i < s.length; i++) out[i] = s.charCodeAt(i);
    return out;
}

export function encodeRel(ytext: Y.Text, index: number, assoc = 0): string {
    const rel = Y.createRelativePositionFromTypeIndex(ytext, index, assoc);
    return bytesToBase64(Y.encodeRelativePosition(rel));
}

/** Current offset of a stored position, or null if this document does not (yet) know it. */
export function decodeRel(doc: Y.Doc, b64: string | null | undefined): number | null {
    if (!b64) return null;
    try {
        const rel = Y.decodeRelativePosition(base64ToBytes(b64));
        return Y.createAbsolutePositionFromRelativePosition(rel, doc)?.index ?? null;
    } catch {
        return null;
    }
}
