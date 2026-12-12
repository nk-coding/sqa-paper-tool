/** The text-layer text before and after a point (for refining the inverse-search column). */
export function textAroundPoint(x: number, y: number): { before: string; after: string } {
    const doc = document as Document & {
        caretPositionFromPoint?: (x: number, y: number) => { offsetNode: Node; offset: number } | null;
    };
    let node: Node | null = null;
    let offset = 0;
    const pos = doc.caretPositionFromPoint?.(x, y);
    if (pos) {
        node = pos.offsetNode;
        offset = pos.offset;
    } else {
        const range = document.caretRangeFromPoint?.(x, y);
        if (range) {
            node = range.startContainer;
            offset = range.startOffset;
        }
    }
    const text = node?.nodeType === Node.TEXT_NODE ? (node.textContent ?? "") : "";
    return { before: text.slice(0, offset), after: text.slice(offset) };
}

/** Page number and position (PDF points, top-left origin) of a pointer event on a rendered page. */
export function pdfPointOf(e: MouseEvent, scale: number): { page: number; x: number; y: number } | null {
    const el = (e.target as HTMLElement | null)?.closest<HTMLElement>("[data-page]");
    if (!el || !scale) return null;
    const box = el.getBoundingClientRect();
    return { page: Number(el.dataset.page), x: (e.clientX - box.left) / scale, y: (e.clientY - box.top) / scale };
}
