/**
 * HTML artefacts in the sandboxed viewer (ADR 2 §9, docs/develop/claim-verification.md "The sandboxed
 * viewer"): the payload of `GET …/sources/{source}/document` and the check it must pass before the frame
 * renders. The server inserts the no-network policy into `srcdoc`; the viewer only renders when that
 * policy is exactly the ADR's, so a server that sent a looser one (or none) shows an error, no frame.
 */
import type { SourceBrief } from "./types";

/** The ADR's "No network" policy, literally (`sources/artefacts.py` `FRAME_CSP` must equal it). */
export const ARTEFACT_FRAME_CSP =
    "default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; img-src data: blob:; " +
    "font-src data:; media-src data: blob:; connect-src 'none'; form-action 'none'; base-uri 'none'";

/** The meta element that must open the srcdoc (after an optional doctype and comments). */
export const ARTEFACT_CSP_META = `<meta http-equiv="Content-Security-Policy" content="${ARTEFACT_FRAME_CSP}">`;

/** One citable element: the static text the checker judges (`chars == 0`: only scripts fill it). */
export interface ArtefactElement {
    key: string;
    selector: string;
    tag: string;
    generated: boolean;
    chars: number;
    text?: string;
    truncated?: boolean;
}

export interface ArtefactRef {
    element: string;
    attribute: string;
    url: string;
}

/** `GET …/sources/{source}/document?version=`. */
export interface ArtefactDocument {
    source: SourceBrief;
    version: string;
    seq: number;
    head: boolean;
    address: string;
    title: string;
    srcdoc: string;
    frame_csp: string;
    elements: ArtefactElement[];
    elements_truncated: boolean;
    text_chars: number;
    scripts: number;
    external_refs: ArtefactRef[];
    external_ref_count: number;
    blocked: string | null;
}

/** Leading doctype and comments the server may keep in front of the policy (as `artefacts._DOCTYPE`). */
const PREAMBLE = /^\s*(?:<!--[\s\S]*?-->\s*)*(?:<!doctype[^>]*>)?/i;

/**
 * Whether the frame may render this document: its policy is the ADR's literal, and the srcdoc starts
 * with that policy's meta element (after an optional doctype and comments), so the parser applies it
 * before anything the page says.
 */
export function artefactFrameIsSafe(doc: Pick<ArtefactDocument, "frame_csp" | "srcdoc"> | null | undefined): boolean {
    if (!doc || typeof doc.srcdoc !== "string" || doc.frame_csp !== ARTEFACT_FRAME_CSP) return false;
    const rest = doc.srcdoc.slice(PREAMBLE.exec(doc.srcdoc)?.[0].length ?? 0);
    return rest.startsWith(ARTEFACT_CSP_META);
}

/** The selector of an element (`el:<key>`) and back. */
export function elementSelector(key: string): string {
    return `el:${key}`;
}

export function elementOf(selector: string | null | undefined): string | null {
    const m = /^el:(.+)$/.exec(String(selector ?? "").trim());
    return m ? m[1] : null;
}

/** Elements whose key, tag or text contains every word of `query` (case-insensitive). */
export function filterElements(elements: ArtefactElement[], query: string): ArtefactElement[] {
    const words = query.toLowerCase().split(/\s+/).filter(Boolean);
    if (!words.length) return elements;
    return elements.filter((e) => {
        const hay = `${e.key} ${e.tag} ${e.text ?? ""}`.toLowerCase();
        return words.every((w) => hay.includes(w));
    });
}
