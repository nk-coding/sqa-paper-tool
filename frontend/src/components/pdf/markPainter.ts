/**
 * Paints a source passage (`PdfPage` props `mark` and `items`) on a rendered page: the passage's words found in
 * the text layer (passageMatch) inside the SyncTeX region, one box per line fragment like a text
 * selection; without a text match, the SyncTeX line boxes themselves (one per typeset line). An
 * `exact` mark (from the build's positions) is no region but the passage itself: its boxes are
 * painted without word matching, each only trimmed to the text on its line (a paragraph's indent
 * or the empty end of its last line stay unmarked). The boxes drawn are returned, so the page can
 * tell which item mark is under the pointer.
 */
import { matchPassage, mergeLineRects, type Box } from "./passageMatch";
import { matchItemRanges } from "./pdfSearch";

export interface TextLayerInfo {
    text: string;
    /** Offset of every item in `text` (+ a trailing sentinel), see joinTextItems. */
    starts: number[];
    divs: HTMLElement[];
}

export interface MarkPaint {
    layer: HTMLElement;
    /** Client rect of the page box the layer is placed in, and the bridge (zoom) scale. */
    base: DOMRect;
    scale: number;
    info: TextLayerInfo;
    /** The SyncTeX boxes of the passage on this page, in layer pixels. */
    region: Box[];
    segments: readonly string[];
    /** `region` is the passage itself (lib/positions): no word matching. */
    exact?: boolean;
    cls: string;
    /** Padding around each line fragment, layer pixels. */
    pad: number;
    /** The item the mark is of (an item mark, `data-mark-key` on its boxes). */
    key?: string;
    /** The mark's colour over its tone's (`--pdf-mark-tone`), e.g. a claim's state (ADR 9). */
    color?: string;
}

function toLayer(r: DOMRect, base: DOMRect, s: number): Box {
    return { left: (r.left - base.left) / s, top: (r.top - base.top) / s, right: (r.right - base.left) / s, bottom: (r.bottom - base.top) / s };
}

/** Which text items lie in the region (a line above or below still counts: SyncTeX is coarse). */
function itemsInRegion(p: MarkPaint): boolean[] {
    return p.info.divs.map((div) => {
        const r = toLayer(div.getBoundingClientRect(), p.base, p.scale);
        const slack = Math.max(r.bottom - r.top, 4) * 1.5;
        return p.region.some((g) => r.bottom >= g.top - slack && r.top <= g.bottom + slack && r.right >= g.left && r.left <= g.right);
    });
}

/** Item index of a character offset (binary search in `starts`). */
function itemAt(starts: number[], offset: number): number {
    let lo = 0;
    let hi = starts.length - 2;
    while (lo < hi) {
        const mid = (lo + hi + 1) >> 1;
        if (starts[mid] <= offset) lo = mid;
        else hi = mid - 1;
    }
    return lo;
}

/** Layer boxes of the characters `start`..`end` of the page text (one per item fragment). */
function rangeBoxes(p: MarkPaint, start: number, end: number): Box[] {
    const out: Box[] = [];
    for (const part of matchItemRanges({ start, end }, p.info.starts)) {
        const node = p.info.divs[part.itemIndex]?.firstChild;
        if (!node || node.nodeType !== Node.TEXT_NODE) continue;
        const len = node.textContent?.length ?? 0;
        const range = document.createRange();
        range.setStart(node, Math.min(part.from, len));
        range.setEnd(node, Math.min(part.to, len));
        for (const r of range.getClientRects()) out.push(toLayer(r, p.base, p.scale));
    }
    return out;
}

/** Each box narrowed to the text items on its line (never widened; a box without text stays). */
export function trimToText(region: readonly Box[], items: readonly Box[]): Box[] {
    return region.map((b) => {
        const mid = (b.top + b.bottom) / 2;
        const on = items.filter((r) => r.top <= mid && r.bottom >= mid && r.right > b.left && r.left < b.right);
        if (!on.length) return b;
        const left = Math.max(b.left, Math.min(...on.map((r) => r.left)));
        const right = Math.min(b.right, Math.max(...on.map((r) => r.right)));
        return right > left ? { ...b, left, right } : b;
    });
}

function boxesOf(p: MarkPaint): Box[] {
    if (p.exact) return trimToText(p.region, p.info.divs.map((div) => toLayer(div.getBoundingClientRect(), p.base, p.scale)));
    const inRegion = itemsInRegion(p);
    const match = p.segments.length
        ? matchPassage(p.info.text, p.segments, (offset) => inRegion[itemAt(p.info.starts, offset)] ?? false)
        : null;
    return match ? rangeBoxes(p, match.start, match.end) : p.region;
}

/** Paint the mark; returns the boxes drawn (layer pixels). */
export function paintMark(p: MarkPaint): Box[] {
    const boxes = mergeLineRects(boxesOf(p), p.pad);
    for (const b of boxes) {
        const el = document.createElement("div");
        el.className = p.cls;
        el.style.left = `${b.left}px`;
        el.style.top = `${b.top}px`;
        el.style.width = `${b.right - b.left}px`;
        el.style.height = `${b.bottom - b.top}px`;
        if (p.key) el.dataset.markKey = p.key;
        if (p.color) el.style.setProperty("--pdf-mark-tone", p.color);
        p.layer.appendChild(el);
    }
    return boxes;
}
