/**
 * Citation markers in analysed papers (ADR 12): which work a marker like "[34]" means. The data a
 * paper's PDF and its sentences need (`GET …/papers/{id}/citations`), the marker as a reader writes it
 * alone, a sentence split around its markers (pills in evidence text), and the marker under a point of
 * a PDF page (the hover card). Backend: access/references.py.
 */
import type { CitationMarker } from "@/types";

/** A parsed reference list entry (GROBID). */
export interface ParsedReference {
    authors?: string[];
    title?: string | null;
    venue?: string | null;
    year?: number | null;
    doi?: string | null;
    arxiv?: string | null;
    raw?: string | null;
}

/** The project paper a reference is, and how it was found. */
export interface ReferenceMatch {
    paper_id: string;
    ref: string;
    title: string;
    year: number | null;
    how: "doi" | "arxiv" | "title";
}

export interface PaperReference {
    key: string;
    label: string | null;
    page: number | null;
    locator: { page: number; rects: number[][] } | null;
    reference: ParsedReference;
    match: ReferenceMatch | null;
}

/** One marker in the PDF (a marker naming several references: one entry each). */
export interface PdfMarker {
    sentence: string;
    ref_key: string;
    marker: string;
    label: string;
    page: number | null;
    rects: number[][];
}

export interface PaperCitations {
    paper_id: string;
    markers: PdfMarker[];
    references: PaperReference[];
}

/** A piece of a printed list or range ("[43,", "46,", "42]") as it reads alone ("[43]"); an
 *  author-year marker keeps its words. Same rule as `marker_label` (access/references.py). */
export function markerLabel(marker: string): string {
    const core = marker.replace(/^[\s[(,;]+|[\s\]),;.]+$/g, "");
    if (!core) return marker.trim();
    return /^[\d\s,–—-]+[a-z]?$/.test(core) ? `[${core}]` : core;
}

export type TextPart = { text: string } | { text: string; refKeys: string[]; marker: string };

/**
 * A sentence split around its markers: plain text, and each marker's core as a pill (its brackets and
 * list commas stay plain text, so "[43, 46]" reads as "[" 43 ", " 46 "]"). Markers whose offsets do
 * not fit the text are left out.
 */
export function splitAtMarkers(text: string, citations: readonly CitationMarker[] | undefined): TextPart[] {
    const spans = new Map<string, { start: number; end: number; marker: string; refKeys: string[] }>();
    for (const c of citations ?? []) {
        if (c.start < 0 || c.end > text.length || c.start >= c.end) continue;
        const id = `${c.start}:${c.end}`;
        const span = spans.get(id) ?? { start: c.start, end: c.end, marker: c.marker, refKeys: [] };
        span.refKeys.push(c.ref_key);
        spans.set(id, span);
    }
    const parts: TextPart[] = [];
    let at = 0;
    for (const s of [...spans.values()].sort((a, b) => a.start - b.start)) {
        if (s.start < at) continue;
        const piece = text.slice(s.start, s.end);
        const m = /^([\s[(,;]*)(.*?)([\s\]),;.]*)$/s.exec(piece)!;
        if (!m[2]) continue;
        parts.push({ text: text.slice(at, s.start) + m[1] });
        parts.push({ text: m[2], refKeys: s.refKeys, marker: s.marker });
        at = s.end - m[3].length;
    }
    parts.push({ text: text.slice(at) });
    return parts.filter((p) => p.text);
}

/** PDF points around a marker's box that still count as on it. */
const PAD = 1.5;

/** The markers at a point of a page (PDF points, top-left origin): one box, its references. */
export function markersAt(markers: readonly PdfMarker[], page: number, x: number, y: number): PdfMarker[] {
    const hit = markers.find((m) => m.page === page && m.rects.some((r) => x >= r[0] - PAD && x <= r[2] + PAD && y >= r[1] - PAD && y <= r[3] + PAD));
    if (!hit) return [];
    const same = (m: PdfMarker) => m.page === hit.page && m.marker === hit.marker && m.sentence === hit.sentence && JSON.stringify(m.rects) === JSON.stringify(hit.rects);
    return markers.filter(same);
}

/** The server can look the work up: it has a DOI, an arXiv id or a title (what it sends out, in that order). */
export function identifiable(r: PaperReference["reference"]): boolean {
    return !!(r.doi || r.arxiv || r.title?.trim());
}
