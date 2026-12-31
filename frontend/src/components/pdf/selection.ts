/**
 * Turning a selection in the text layer into something worth quoting.
 *
 * Pure and tested, because both halves are about what a MODEL reads. A passage
 * pasted with its column breaks intact reads to a language model like broken
 * prose, and a passage cut mid-word reads like a transcription error.
 */

/** Longest passage kept; a longer selection is cut at a word boundary. */
export const MAX_QUOTE_CHARS = 2000;

/**
 * A text-layer selection as one readable paragraph.
 *
 * The layer breaks every line, and German theses hyphenate across them, so
 * line breaks are JOINED rather than kept and `Zug-\nfestigkeit` becomes
 * `Zugfestigkeit`. Soft hyphens go entirely.
 */
export function cleanPdfSelection(raw: string): string {
    return cap(
        raw
            .replace(/­/g, "")
            .replace(/(\p{Ll})-[ \t]*\n[ \t]*(\p{Ll})/gu, "$1$2")
            .replace(/[ \t]*\n[ \t]*/g, " ")
            .replace(/[ \t]{2,}/g, " ")
            .trim(),
    );
}

/** Cut over-long text at a word boundary near the cap. */
function cap(text: string): string {
    if (text.length <= MAX_QUOTE_CHARS) return text;
    const cut = text.slice(0, MAX_QUOTE_CHARS);
    const space = cut.lastIndexOf(" ");
    return `${(space > MAX_QUOTE_CHARS * 0.6 ? cut.slice(0, space) : cut).trimEnd()} […]`;
}

/**
 * Which page a DOM node sits on, from the `data-page` the page component
 * stamps on itself. The agent gets the passage AND the page it has to cite.
 */
export function pageOfNode(node: Node | null): number | null {
    if (!node) return null;
    const el = node.nodeType === 1 ? (node as Element) : node.parentElement;
    const raw = el?.closest<HTMLElement>("[data-page]")?.dataset.page;
    const n = Number(raw);
    return raw && Number.isFinite(n) && n > 0 ? n : null;
}

/** The page span of a range: start page and end page, in order. */
export function pagesOfRange(
    range: Pick<Range, "startContainer" | "endContainer">,
    fallback: number,
): { from: number; to: number } {
    const a = pageOfNode(range.startContainer) ?? fallback;
    const b = pageOfNode(range.endContainer) ?? a;
    return { from: Math.min(a, b), to: Math.max(a, b) };
}

/** A point on a page in PDF points from the page's top-left corner. */
export interface PagePoint {
    page: number;
    x: number;
    y: number;
}

/** A text selection in a PDF as the viewer hands it on: its text, page span and two ends. */
export interface PdfSelection {
    text: string;
    from: number;
    to: number;
    /** The middle of the first line's left edge and of the last line's right edge; null when unknown. */
    start: PagePoint | null;
    end: PagePoint | null;
    /** The page's text right before and after it (what a selection of generated text is placed by). */
    before?: string;
    after?: string;
}

/** Characters of the page's text handed on around a selection. */
const CONTEXT_CHARS = 160;

/** The text of a range's pages right before and after it. */
export function selectionContext(range: Range): { before: string; after: string } {
    const layer = (node: Node) => (node.nodeType === 1 ? (node as Element) : node.parentElement)?.closest("[data-page]")?.querySelector(".pdf-text-layer");
    const text = (node: Node, set: (r: Range) => void) => {
        const el = layer(node);
        if (!el) return "";
        const r = document.createRange();
        r.selectNodeContents(el);
        set(r);
        return r.toString();
    };
    return {
        before: text(range.startContainer, (r) => r.setEnd(range.startContainer, range.startOffset)).slice(-CONTEXT_CHARS),
        after: text(range.endContainer, (r) => r.setStart(range.endContainer, range.endOffset)).slice(0, CONTEXT_CHARS),
    };
}

function pagePoint(node: Node, clientX: number, clientY: number, scale: number): PagePoint | null {
    const el = (node.nodeType === 1 ? (node as Element) : node.parentElement)?.closest<HTMLElement>("[data-page]");
    if (!el || !scale) return null;
    const box = el.getBoundingClientRect();
    return { page: Number(el.dataset.page), x: (clientX - box.left) / scale, y: (clientY - box.top) / scale };
}

/** Where a range starts and ends on its pages (`scale`: CSS pixels per PDF point). */
export function selectionEnds(range: Range, scale: number): { start: PagePoint | null; end: PagePoint | null } {
    // Line fragments only: the text layer's end-of-content box spans the whole page.
    const rects = Array.from(range.getClientRects()).filter((r) => r.width > 0 && r.height > 0 && r.height < 120);
    const a = rects[0];
    const b = rects[rects.length - 1];
    if (!a || !b) return { start: null, end: null };
    return {
        start: pagePoint(range.startContainer, a.left + 1, (a.top + a.bottom) / 2, scale),
        end: pagePoint(range.endContainer, b.right - 1, (b.top + b.bottom) / 2, scale),
    };
}

type Box = { top: number; bottom: number; left: number; right: number };

/** Room (px) between the selection bar and the selected lines, and kept to the stage's edges. */
export const SELECTION_BAR_GAP = 6;

/**
 * Where the selection bar goes, in the stage's coordinates (its left/top), and the side of the
 * selection it is on: above the first selected line when it fits there, otherwise below the last
 * one — never over the lines that are selected or the line right under them. Centred on the
 * selection, clamped into the stage. `rects` are the selection's line boxes relative to the stage.
 * `prefer: "bottom"` (a phone, ADR 7: its own selection menu sits above the selection) tries below
 * first and goes above only when there is no room below.
 */
export function selectionBarPlace(
    rects: Box[],
    stage: { width: number; height: number },
    bar: { width: number; height: number },
    prefer: "top" | "bottom" = "top",
): { x: number; y: number; side: "top" | "bottom" } {
    const g = SELECTION_BAR_GAP;
    const first = rects[0];
    const last = rects[rects.length - 1];
    const left = Math.min(...rects.map((r) => r.left));
    const right = Math.max(...rects.map((r) => r.right));
    const x = Math.max(g, Math.min((left + right) / 2 - bar.width / 2, stage.width - bar.width - g));
    const above = first.top - g - bar.height;
    const below = last.bottom + g;
    if (prefer === "bottom" && below + bar.height <= stage.height - g) return { x, y: below, side: "bottom" };
    if (above >= g) return { x, y: above, side: "top" };
    return { x, y: Math.max(g, Math.min(below, stage.height - bar.height - g)), side: "bottom" };
}
