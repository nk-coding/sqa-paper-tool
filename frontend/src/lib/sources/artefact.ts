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

/** The policy's meta element (`sources/artefacts.py` `CSP_META`). */
export const ARTEFACT_CSP_META = `<meta http-equiv="Content-Security-Policy" content="${ARTEFACT_FRAME_CSP}">`;

/** What every srcdoc must start with, literally (`sources/artefacts.py` `SRCDOC_PREFIX`): our doctype, then the policy. */
export const ARTEFACT_SRCDOC_PREFIX = `<!DOCTYPE html>${ARTEFACT_CSP_META}`;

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

/**
 * Whether the frame may render this document: its policy is the ADR's literal, and the srcdoc starts with
 * exactly {@link ARTEFACT_SRCDOC_PREFIX}, so the parser applies the policy before anything the page says.
 * A plain prefix comparison: nothing of the author's text is parsed (a leading "comment" can end at `<!-->`
 * and run a script before a policy placed after it).
 */
export function artefactFrameIsSafe(doc: Pick<ArtefactDocument, "frame_csp" | "srcdoc"> | null | undefined): boolean {
    if (!doc || typeof doc.srcdoc !== "string" || doc.frame_csp !== ARTEFACT_FRAME_CSP) return false;
    return doc.srcdoc.startsWith(ARTEFACT_SRCDOC_PREFIX);
}

/** The selector of an element (`el:<key>`) and back. */
export function elementSelector(key: string): string {
    return `el:${key}`;
}

export function elementOf(selector: string | null | undefined): string | null {
    const m = /^el:(.+)$/.exec(String(selector ?? "").trim());
    return m ? m[1] : null;
}

/** What the app tells the marks script in the frame (viewers/artefactMarks.js); a part changes only what it names. */
export interface ArtefactMarks {
    elements?: Pick<ArtefactElement, "key" | "tag" | "generated" | "text">[];
    /** The chosen (or, in Verify, the cited) element: marked strongly and brought into view. */
    chosen: string | null;
    /** The other elements claims cite: marked lightly. */
    cited: string[];
    /** Hovering outlines and clicking picks an element. */
    pick: boolean;
}

/** What the frame answers: an element was clicked, or whether the chosen one can be seen on the page. */
export type ArtefactReply = { pick: string } | { chosen: string; shown: boolean };

/** The page for the frame: the checked policy, then our marks script, then the author's page unchanged. */
export function artefactPage(doc: Pick<ArtefactDocument, "srcdoc">, marksScript: string): string {
    return `${ARTEFACT_SRCDOC_PREFIX}<script>${marksScript}</script>${doc.srcdoc.slice(ARTEFACT_SRCDOC_PREFIX.length)}`;
}

/** A reply of the frame that names an element of this document, else null (nothing else is acted on). */
export function artefactReply(data: unknown, elements: ArtefactElement[]): ArtefactReply | null {
    if (typeof data !== "object" || data === null) return null;
    const d = data as Record<string, unknown>;
    const known = (key: unknown): key is string => typeof key === "string" && elements.some((e) => e.key === key);
    if (known(d.pick)) return { pick: d.pick };
    if (known(d.chosen) && typeof d.shown === "boolean") return { chosen: d.chosen, shown: d.shown };
    return null;
}
