/**
 * Dragging one item of a paper (a sentence, figure, table, equation, section) out of the literature
 * — the reader's structure list, a PDF text selection, search hits — into the manuscript: the editor
 * cites the paper there and links the sentence as a claim with the item as evidence; a claim card of
 * the review margin takes it as evidence. The drag carries {@link EVIDENCE_DRAG_MIME} with one item's
 * address and its own text (capped, never more of the paper), next to `text/plain` (the address).
 *
 * Members only: the reader is not open to share-link guests, and drop targets refuse other projects.
 */

export const EVIDENCE_DRAG_MIME = "application/x-sqa-evidence+json";
/** The item's text travels for the Alt+drop quotation only; the quotation itself is capped again. */
export const MAX_DRAG_TEXT = 1000;

export interface EvidenceDrag {
    projectId: string;
    paperId: string;
    paperRef: string;
    /** Item key (`s:12`, `fig:3`); empty for a PDF selection, resolved by its text on drop. */
    itemKey: string;
    text: string;
    kind: string;
    /** Page of a PDF selection (narrows the lookup of its item). */
    page?: number;
}

export function evidenceAddress(d: Pick<EvidenceDrag, "paperRef" | "itemKey">): string {
    return d.itemKey ? `${d.paperRef}#${d.itemKey}` : d.paperRef;
}

/** Put `payload` on a starting drag (copy only). */
export function setEvidenceDrag(event: DragEvent, payload: EvidenceDrag): void {
    const dt = event.dataTransfer;
    if (!dt) return;
    const capped = { ...payload, text: payload.text.slice(0, MAX_DRAG_TEXT) };
    dt.setData(EVIDENCE_DRAG_MIME, JSON.stringify(capped));
    if (payload.itemKey) dt.setData("text/plain", evidenceAddress(payload));
    dt.effectAllowed = "copy";
}

/** A drag that carries an item (readable during dragover: only the types are). */
export function hasEvidenceDrag(dt: DataTransfer | null | undefined): boolean {
    return !!dt && [...dt.types].includes(EVIDENCE_DRAG_MIME);
}

const str = (v: unknown, max = 1000) => (typeof v === "string" ? v.slice(0, max) : "");

/** The dropped item, or null for anything else (or a malformed payload). */
export function readEvidenceDrag(dt: DataTransfer | null | undefined): EvidenceDrag | null {
    if (!hasEvidenceDrag(dt)) return null;
    try {
        const raw = JSON.parse(dt!.getData(EVIDENCE_DRAG_MIME)) as Record<string, unknown>;
        const d: EvidenceDrag = {
            projectId: str(raw.projectId), paperId: str(raw.paperId), paperRef: str(raw.paperRef),
            itemKey: str(raw.itemKey, 200), text: str(raw.text, MAX_DRAG_TEXT), kind: str(raw.kind, 40),
        };
        if (typeof raw.page === "number" && raw.page >= 1) d.page = Math.floor(raw.page);
        return d.projectId && d.paperId && d.paperRef ? d : null;
    } catch {
        return null;
    }
}
