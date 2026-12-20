/**
 * Where a draft's popover sits (ADR 11 §4): *Comment* and *Suggest edit* are written in a small form at
 * the selection, not in the side panel. An anchor is read again on every frame while the popover is
 * open, so it follows the editor's scrolling; null while the passage is out of view.
 */
import type * as Monaco from "monaco-editor";
import type { DraftAnchor, DraftKind } from "@/lib/annotations/store";

/** The kinds written in a popover at the selection; the others need the panel's room (the evidence picker). */
export const POPOVER_DRAFTS: readonly DraftKind[] = ["comment", "suggest"];

/** The selection `from`..`to` of a Monaco editor as a popover anchor (viewport px). */
export function editorDraftAnchor(editor: Monaco.editor.ICodeEditor, from: number, to: number): DraftAnchor {
    return () => {
        const model = editor.getModel();
        const dom = editor.getDomNode();
        if (!model || !dom) return null;
        const start = model.getPositionAt(from);
        const end = model.getPositionAt(to);
        const a = editor.getScrolledVisiblePosition(start);
        const b = editor.getScrolledVisiblePosition(end);
        if (!a || !b) return null;
        const box = dom.getBoundingClientRect();
        const top = box.top + a.top;
        const bottom = box.top + b.top + b.height;
        if (bottom < box.top || top > box.bottom) return null;
        return { left: box.left + a.left, top, bottom };
    };
}

/** A fixed rectangle (a PDF selection's, taken when it was picked) as an anchor. */
export function rectDraftAnchor(rect: Pick<DOMRect, "left" | "top" | "bottom">): DraftAnchor {
    const at = { left: rect.left, top: rect.top, bottom: rect.bottom };
    return () => at;
}
