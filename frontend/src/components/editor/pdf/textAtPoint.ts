/** The text node and offset under a point (the text layer's), or null. */
function caretAt(x: number, y: number): { node: Text; offset: number } | null {
    const doc = document as Document & {
        caretPositionFromPoint?: (x: number, y: number) => { offsetNode: Node; offset: number } | null;
    };
    const pos = doc.caretPositionFromPoint?.(x, y);
    const range = pos ? null : document.caretRangeFromPoint?.(x, y);
    const node = pos ? pos.offsetNode : range?.startContainer;
    const offset = pos ? pos.offset : (range?.startOffset ?? 0);
    return node?.nodeType === Node.TEXT_NODE ? { node: node as Text, offset } : null;
}

/** The text-layer text before and after a point (for refining the inverse-search column). */
export function textAroundPoint(x: number, y: number): { before: string; after: string } {
    const at = caretAt(x, y);
    const text = at?.node.textContent ?? "";
    return { before: text.slice(0, at?.offset ?? 0), after: text.slice(at?.offset ?? 0) };
}

/**
 * The bracketed citation label a text sits in at `offset` ("[10]", "[3, 4]", "[Knu84]"): its
 * bounds in the text, or null outside brackets or for brackets that hold no label (a long phrase,
 * math). For documents without hyperref's citation links (citeHover.ts).
 */
export function citeLabelIn(text: string, offset: number): { from: number; to: number } | null {
    const open = text.lastIndexOf("[", offset);
    const close = text.indexOf("]", offset);
    if (open < 0 || close < 0 || text.lastIndexOf("]", offset - 1) > open) return null;
    const inner = text.slice(open + 1, close);
    return inner.length <= 40 && /^\s*[\p{L}\p{N}+.\-–]+(?:\s*[,;]\s*[\p{L}\p{N}+.\-–]+)*\s*$/u.test(inner)
        ? { from: open, to: close + 1 }
        : null;
}

/** The citation label under a point and its box on screen, or null. */
export function citeLabelAt(x: number, y: number): { label: string; box: DOMRect } | null {
    const at = caretAt(x, y);
    const text = at?.node.textContent ?? "";
    const span = at && citeLabelIn(text, at.offset);
    if (!at || !span) return null;
    const range = document.createRange();
    range.setStart(at.node, span.from);
    range.setEnd(at.node, span.to);
    return { label: text.slice(span.from, span.to), box: range.getBoundingClientRect() };
}

/** Page number and position (PDF points, top-left origin) of a pointer event on a rendered page. */
export function pdfPointOf(e: MouseEvent, scale: number): { page: number; x: number; y: number } | null {
    const el = (e.target as HTMLElement | null)?.closest<HTMLElement>("[data-page]");
    if (!el || !scale) return null;
    const box = el.getBoundingClientRect();
    return { page: Number(el.dataset.page), x: (e.clientX - box.left) / scale, y: (e.clientY - box.top) / scale };
}
