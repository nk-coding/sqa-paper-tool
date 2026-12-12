/**
 * Anchors that need a person: orphaned ones (text gone) are re-attached to a passage the user
 * selects; fuzzy ones (found again by similarity) can also simply be confirmed where they are.
 * Both go through `PUT …/anchor` and end up `ok` with confidence 1. Owner: G.
 */
import type { AnnotKind } from "./ranges";
import type { Anchor, RangeBody } from "./types";

/** "orphaned" and "fuzzy" anchors get the re-attach actions; "ok" ones nothing. */
export function needsAttention(anchor: Anchor): boolean {
    return anchor.state === "orphaned" || anchor.state === "fuzzy";
}

/**
 * Body that confirms a fuzzy anchor where it was found: its file, the server's offsets and the
 * sticky positions the server stored with it. Null when there is nothing to confirm.
 */
export function confirmBody(anchor: Anchor): RangeBody | null {
    if (anchor.state !== "fuzzy" || !anchor.file_id || anchor.start == null || anchor.end == null) return null;
    const body: RangeBody = { file_id: anchor.file_id, start: anchor.start, end: anchor.end };
    return anchor.rel_start && anchor.rel_end ? { ...body, rel_start: anchor.rel_start, rel_end: anchor.rel_end } : body;
}

/** Confidence as a whole percentage for the "approximate position" pill. */
export function confidencePct(anchor: Anchor): number {
    return Math.round(Math.max(0, Math.min(1, anchor.confidence || 0)) * 100);
}

/** The annotation being re-attached: what it was, and the passage the user picked for it. */
export interface Reattach {
    kind: AnnotKind;
    id: string;
    quote: string;
    path: string;
}

export interface PickedPassage {
    range: RangeBody;
    quote: string;
    path: string;
}
