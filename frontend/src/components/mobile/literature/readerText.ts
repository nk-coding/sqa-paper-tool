/**
 * The phone reader's Text view (ADR 7 §3): the paper as reflowed text (`GET …/papers/{id}/text`), its
 * figures and tables placed in the flow by page, and the sentences the project cites as evidence marked
 * E1, E2 … in reading order (each mark knows the claims that cite it). Pure.
 */
import type { Claim } from "@/lib/annotations/types";
import { isSourceEvidence } from "@/lib/annotations/types";
import type { TextBlock } from "@/types";

const FLOATS = new Set<TextBlock["kind"]>(["figure", "table"]);

/**
 * Figures and tables after the last block of text on their page or before it (the analysis may list
 * them after the body); the text keeps its order, floats without a page keep their place.
 */
export function placeFloats(blocks: readonly TextBlock[]): TextBlock[] {
    const flow = blocks.filter((b) => !FLOATS.has(b.kind) || b.page == null);
    for (const float of blocks.filter((b) => FLOATS.has(b.kind) && b.page != null)) {
        let after = -1;
        flow.forEach((b, i) => {
            if (!FLOATS.has(b.kind) && b.page != null && b.page <= float.page!) after = i;
        });
        let at = after < 0 ? flow.length : after + 1;
        while (after >= 0 && at < flow.length && FLOATS.has(flow[at].kind)) at++;
        flow.splice(at, 0, float);
    }
    return flow;
}

/** What the reader shows: the reflowed text or the PDF (ReaderBar). */
export type ReaderMode = "text" | "pdf";

/** A figure or table of the text. */
export type FloatBlock = Extract<TextBlock, { kind: "figure" | "table" }>;

export interface EvidenceMark {
    /** E1, E2 … in reading order. */
    no: number;
    claimIds: string[];
}

/** The claims citing each item of the paper (`paperId`), keyed by item key. */
function citing(claims: readonly Claim[], paperId: string): Map<string, string[]> {
    const by = new Map<string, string[]>();
    for (const c of claims) {
        for (const e of c.evidence) {
            if (isSourceEvidence(e) || e.paper_id !== paperId || e.state === "lost") continue;
            const ids = by.get(e.item_key) ?? [];
            if (!ids.includes(c.id)) by.set(e.item_key, [...ids, c.id]);
        }
    }
    return by;
}

/** Every cited sentence, figure or table of the text, numbered in reading order. */
export function evidenceMarks(blocks: readonly TextBlock[], claims: readonly Claim[], paperId: string): Map<string, EvidenceMark> {
    const by = citing(claims, paperId);
    const marks = new Map<string, EvidenceMark>();
    const mark = (key: string | null) => {
        const ids = key ? by.get(key) : undefined;
        if (key && ids && !marks.has(key)) marks.set(key, { no: marks.size + 1, claimIds: ids });
    };
    for (const b of blocks) {
        if (b.kind === "paragraph") b.sentences.forEach((s) => mark(s.key));
        else mark(b.key);
    }
    return marks;
}
