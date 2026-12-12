/** A document range as sent to F: offsets plus Yjs sticky positions when encodable. Owner: G. */
import type * as Y from "yjs";
import { encodeRel } from "@/lib/collab/relpos";
import type { RangeBody } from "@/lib/annotations/types";

export function relRange(ytext: Y.Text | null, fileId: string, start: number, end: number): RangeBody {
    const body: RangeBody = { file_id: fileId, start, end };
    if (!ytext) return body;
    try {
        // The start sticks to the text after it, the end to the text before it, so typing at
        // either edge does not grow the annotation.
        return { ...body, rel_start: encodeRel(ytext, start, 0), rel_end: encodeRel(ytext, end, -1) };
    } catch {
        return body;
    }
}
