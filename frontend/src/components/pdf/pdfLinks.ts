/**
 * Links of a PDF (docs/develop/architecture.md, "Zoom and links"): the link annotations of a page
 * (hyperref's citations, \ref, the table of contents, URLs; links in a paper's PDF) as boxes over
 * the page, where each leads, and where a destination lies. The viewer draws them over the text
 * layer: an internal link scrolls the viewer to its destination, an external one opens in a new tab.
 * A citation link of the manuscript (`cite.<key>`) also names the cited paper (hover card).
 */

/** Where a link leads: a web address, or a destination in the same document (named or explicit). */
export type LinkTarget = { kind: "url"; url: string } | { kind: "dest"; dest: string | unknown[] };

/** A link over a page: its box as shares (0..1) of the page's box, top-left origin, and its target. */
export interface PdfLink {
    left: number;
    top: number;
    width: number;
    height: number;
    target: LinkTarget;
}

/** The parts of a pdf.js annotation a link is read from. */
export interface LinkAnnotation {
    subtype?: string;
    url?: string;
    dest?: unknown;
    rect?: number[];
}

/** Web addresses a link may open; anything else (javascript:, file:, data:) is not a link here. */
const SAFE_URL = /^(https?:|mailto:)/i;

/** Where a pdf.js annotation leads, or null when it is no link or leads somewhere it may not. */
export function linkTargetOf(a: LinkAnnotation): LinkTarget | null {
    if (a.subtype !== "Link") return null;
    if (typeof a.url === "string" && SAFE_URL.test(a.url)) return { kind: "url", url: a.url };
    if ((typeof a.dest === "string" && a.dest) || (Array.isArray(a.dest) && a.dest.length)) {
        return { kind: "dest", dest: a.dest as string | unknown[] };
    }
    return null;
}

/**
 * The cite key a hyperref destination stands for: `cite.<key>` (natbib, plain \bibitem), biblatex's
 * `cite.<refsection>@<key>`; null for any other destination.
 */
export function citeKeyOf(target: LinkTarget | null | undefined): string | null {
    if (target?.kind !== "dest" || typeof target.dest !== "string") return null;
    const m = /^cite\.(?:\d+@)?(.+)$/.exec(target.dest);
    return m ? m[1] : null;
}

/** The links of a page, from its annotations and its viewport at scale 1 (handles rotation). */
export function pageLinks(
    annotations: readonly LinkAnnotation[],
    viewport: { width: number; height: number; convertToViewportPoint(x: number, y: number): number[] },
): PdfLink[] {
    const out: PdfLink[] = [];
    for (const a of annotations) {
        const target = linkTargetOf(a);
        if (!target || !a.rect || a.rect.length !== 4 || !viewport.width || !viewport.height) continue;
        const [x1, y1] = viewport.convertToViewportPoint(a.rect[0], a.rect[1]);
        const [x2, y2] = viewport.convertToViewportPoint(a.rect[2], a.rect[3]);
        const left = Math.min(x1, x2);
        const top = Math.min(y1, y2);
        out.push({
            left: left / viewport.width,
            top: top / viewport.height,
            width: Math.abs(x2 - x1) / viewport.width,
            height: Math.abs(y2 - y1) / viewport.height,
            target,
        });
    }
    return out;
}

/**
 * The point an explicit destination names on its page, in PDF user space, or null for the page's
 * top (`/Fit`, `/FitB`, `/FitV`, a missing coordinate). `[page, {name}, ...args]`.
 */
export function destPoint(dest: readonly unknown[]): { x: number; y: number } | null {
    const kind = (dest[1] as { name?: string } | undefined)?.name;
    const args = dest.slice(2).map((v) => (typeof v === "number" ? v : null));
    const at = (x: number | null, y: number | null) => (y === null ? null : { x: x ?? 0, y });
    switch (kind) {
        case "XYZ":
            return at(args[0], args[1]);
        case "FitH":
        case "FitBH":
            return at(null, args[0]);
        case "FitR":
            return at(args[0], args[3]);
        default:
            return null;
    }
}

/** A destination's place: its page (1-based) and its top in PDF points from the page's top (null: the page's top). */
export interface DestPlace {
    page: number;
    top: number | null;
}

/** What `resolveDest` needs of a pdf.js document. */
export interface DestDocument {
    getDestination(id: string): Promise<unknown[] | null>;
    getPageIndex(ref: never): Promise<number>;
    getPage(n: number): Promise<{ getViewport(o: { scale: number }): { convertToViewportPoint(x: number, y: number): number[] } }>;
    numPages: number;
}

/** Where a destination (named or explicit) lies in the document, or null when it names nothing there. */
export async function resolveDest(doc: DestDocument, dest: string | readonly unknown[]): Promise<DestPlace | null> {
    try {
        const explicit = typeof dest === "string" ? await doc.getDestination(dest) : dest;
        if (!Array.isArray(explicit) || !explicit.length) return null;
        const ref = explicit[0];
        const index = typeof ref === "number" ? ref : ref && typeof ref === "object" ? await doc.getPageIndex(ref as never) : -1;
        if (!Number.isInteger(index) || index < 0 || index >= doc.numPages) return null;
        const point = destPoint(explicit);
        if (!point) return { page: index + 1, top: null };
        const vp = (await doc.getPage(index + 1)).getViewport({ scale: 1 });
        const [, y] = vp.convertToViewportPoint(point.x, point.y);
        return { page: index + 1, top: Math.max(0, y) };
    } catch {
        return null; // a broken destination, or the document was replaced meanwhile
    }
}
