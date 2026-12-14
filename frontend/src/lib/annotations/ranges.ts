/**
 * Where annotations sit in a live document. Pure helpers (no editor, no Yjs) so the
 * editor extension and the panels agree and tests can drive them. Owner: G.
 *
 * Positions come from the anchor's Yjs RelativePositions when they still decode (they
 * follow every edit), else from the server's last resolved `start`/`end`.
 */
import { markerState, type MarkerState } from "./review";
import { authorTone } from "@/lib/trackChanges/overlay";
import type { Anchor, Claim, ClaimStatus, Suggestion, Thread } from "./types";

export type AnnotKind = "thread" | "claim" | "suggestion";

export interface Range {
    from: number;
    to: number;
}

/** One annotation placed in the open document. */
export interface Placed extends Range {
    kind: AnnotKind;
    id: string;
    status?: ClaimStatus;
    replacement?: string;
    /** Found by fuzzy search, not yet confirmed: drawn with a dashed underline. */
    fuzzy?: boolean;
    /** Claims: the review marker (people's state, or that the checker disagrees). */
    marker?: MarkerState;
    /** Suggestions: the author's colour (`authorTone`), typed with track changes on, the own caret at its end. */
    tone?: number;
    tracked?: boolean;
    caret?: boolean;
}

export type Decode = (b64: string) => number | null;

const clamp = (n: number, len: number) => Math.max(0, Math.min(len, n));

/** The anchor's current range in a document of `len` characters; null when orphaned. */
export function anchorRange(anchor: Anchor, decode: Decode, len: number): Range | null {
    if (anchor.state === "orphaned") return null;
    const live = (b64: string | null) => (b64 ? decode(b64) : null);
    const from = clamp(live(anchor.rel_start) ?? anchor.start, len);
    const to = clamp(live(anchor.rel_end) ?? anchor.end, len);
    return { from, to: Math.max(from, to) };
}

export interface AnnotationData {
    threads: readonly Thread[];
    claims: readonly Claim[];
    suggestions: readonly Suggestion[];
}

/** Open threads, all claims and pending suggestions of `fileId`, in document order. */
export function placementsFor(fileId: string, data: AnnotationData, decode: Decode, len: number): Placed[] {
    const out: Placed[] = [];
    const place = (anchor: Anchor, extra: Omit<Placed, "from" | "to">) => {
        if (anchor.file_id !== fileId) return;
        const r = anchorRange(anchor, decode, len);
        if (r) out.push(anchor.state === "fuzzy" ? { ...extra, ...r, fuzzy: true } : { ...extra, ...r });
    };
    for (const t of data.threads) if (!t.resolved_at) place(t.anchor, { kind: "thread", id: t.id });
    for (const c of data.claims) place(c.anchor, { kind: "claim", id: c.id, status: c.status, marker: markerState(c) });
    for (const s of data.suggestions) {
        if (s.status !== "pending") continue;
        const own = { tone: authorTone(s), ...(s.tracked ? { tracked: true } : {}), ...(s.caret ? { caret: true } : {}) };
        place(s.anchor, { kind: "suggestion", id: s.id, replacement: s.replacement, ...own });
    }
    return out.sort((a, b) => a.from - b.from || a.to - b.to);
}

/** Annotations under `pos`, the tightest first (what a click on the text means). */
export function pickAt(placed: readonly Placed[], pos: number): Placed[] {
    return placed
        .filter((p) => p.from <= pos && pos <= p.to && (p.to > p.from || p.kind === "suggestion"))
        .sort((a, b) => a.to - a.from - (b.to - b.from));
}

/** Annotations grouped by the start of the line they begin on (gutter markers). */
export function groupByLine(placed: readonly Placed[], lineStart: (pos: number) => number): Map<number, Placed[]> {
    const out = new Map<number, Placed[]>();
    for (const p of placed) {
        const at = lineStart(p.from);
        const list = out.get(at);
        if (list) list.push(p);
        else out.set(at, [p]);
    }
    return out;
}

/** Live range of an annotation if the editor placed it, else the anchor's last known one. */
export function revealRange(anchor: Anchor, live?: Range | null): Range {
    return live ?? { from: anchor.start, to: anchor.end };
}
