/**
 * `\cite` sites from GET /claims/scan → "unlinked citations" and the body that turns one
 * into a citation claim; the claim form's defaults from GET /claims/context. Owner: G.
 */
import type { ClaimContext, ClaimKind, RangeBody, ScanSite } from "./types";

/** Sticky-position encoder for an open file (null when the file is not open). */
export type EncodeRange = (fileId: string, start: number, end: number) => { rel_start: string; rel_end: string } | null;

/** Cite sites that no claim covers yet, in file/line order. */
export function unlinkedSites(sites: readonly ScanSite[]): ScanSite[] {
    return sites
        .filter((s) => !s.claim_id)
        .sort((a, b) => a.path.localeCompare(b.path) || a.line - b.line || a.start - b.start);
}

/** Body of POST /claims for a cite site: its sentence range, kind `citation`, live anchors if open. */
export function scanToClaimBody(site: ScanSite, encode?: EncodeRange): RangeBody & { kind: "citation" } {
    const body: RangeBody & { kind: "citation" } = { file_id: site.file_id, start: site.start, end: site.end, kind: "citation" };
    const rel = encode?.(site.file_id, site.start, site.end);
    return rel ? { ...body, ...rel } : body;
}

/** Starting values of the claim form for a selection, from GET /claims/context. */
export interface ClaimFormDefaults {
    keys: string;
    /** Offer to anchor the whole sentence (its cite lies outside the selection or at the cursor). */
    offerSentence: boolean;
}

export function claimFormDefaults(ctx: Pick<ClaimContext, "cite_keys" | "source"> | null): ClaimFormDefaults {
    if (!ctx) return { keys: "", offerSentence: false };
    return { keys: ctx.cite_keys.join(", "), offerSentence: ctx.source === "sentence" };
}

/**
 * Kind and keys of a new claim, from its one field, the cited keys: with keys it is a citation claim,
 * without a free one. `text` null (nothing known about the passage yet, nothing typed): the server reads them off the text.
 */
export function claimKindOf(text: string | null): { kind?: ClaimKind; keys?: string[] } {
    if (text === null) return {};
    const keys = parseKeys(text);
    return keys.length ? { kind: "citation", keys } : { kind: "free" };
}

/** Cite keys typed into the form ("a, b c") → unique, trimmed keys. */
export function parseKeys(text: string): string[] {
    return [...new Set(text.split(/[\s,;]+/).map((k) => k.trim()).filter(Boolean))];
}
