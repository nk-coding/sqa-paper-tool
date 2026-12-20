/** Select and scroll to a {@link Reveal} in a Monaco editor. */
import type * as Monaco from "monaco-editor";
import type { Reveal } from "@/components/editor/context";
import { columnBySurroundingText } from "@/lib/synctex";

type Editor = Monaco.editor.IStandaloneCodeEditor;
type Model = Monaco.editor.ITextModel;

/** The (clamped) offsets of a reveal: character offsets, or a 1-based line + 0-based column. */
export function revealRange(model: Model, reveal: Reveal): { from: number; to: number } {
    const length = model.getValueLength();
    const clamp = (n: number) => Math.max(0, Math.min(n, length));
    if ("from" in reveal) return { from: clamp(reveal.from), to: clamp(reveal.to ?? reveal.from) };
    const line = Math.max(1, Math.min(reveal.line, model.getLineCount()));
    const maxColumn = model.getLineMaxColumn(line);
    const pos = model.getOffsetAt({ lineNumber: line, column: Math.min(1 + Math.max(0, reveal.column ?? 0), maxColumn) });
    return { from: pos, to: pos };
}

export function applyReveal(editor: Editor, reveal: Reveal, focus = true): void {
    const model = editor.getModel();
    if (!model) return;
    const { from, to } = revealRange(model, reveal);
    const a = model.getPositionAt(from);
    const b = model.getPositionAt(to);
    editor.setSelection({
        selectionStartLineNumber: a.lineNumber, selectionStartColumn: a.column,
        positionLineNumber: b.lineNumber, positionColumn: b.column,
    });
    editor.revealRangeInCenterIfOutsideViewport({ startLineNumber: a.lineNumber, startColumn: a.column, endLineNumber: b.lineNumber, endColumn: b.column });
    if (focus) editor.focus();
}

/** Line + column of an inverse search, the column found from the text around the PDF click. */
export function revealFromPdfText(model: Model, line: number, before: string, after: string): Reveal {
    if (line < 1 || line > model.getLineCount()) return { line };
    const column = before || after ? columnBySurroundingText(model.getLineContent(line), before, after) : null;
    return column === null ? { line } : { line, column };
}

/** How long a reveal waits for its editor to be laid out on screen (ms); after that it is applied anyway. */
export const LAYOUT_WAIT_MS = 5000;
/** Frames the editor's size must stay the same to count as laid out (panels opening around it settle). */
export const STABLE_FRAMES = 3;

type Sized = Pick<Editor, "getLayoutInfo" | "getDomNode">;

/** The editor's size on screen, or null while it has none (inside a hidden view, tab or collapsed pane). */
export function screenSize(editor: Sized): string | null {
    const node = editor.getDomNode();
    const info = editor.getLayoutInfo();
    return node?.isConnected && node.getClientRects().length && info.height > 0 ? `${info.width}x${info.height}` : null;
}

/**
 * Resolves once the editor is on screen and its size has stayed the same for `STABLE_FRAMES` frames,
 * or after `waitMs`: a reveal in a hidden or still growing editor centres in the wrong box.
 */
export function whenLaidOut(editor: Sized, waitMs = LAYOUT_WAIT_MS, frame: (fn: () => void) => void = requestAnimationFrame): Promise<void> {
    const until = Date.now() + waitMs;
    let last: string | null = null;
    let same = 0;
    return new Promise((resolve) => {
        const check = () => {
            const size = screenSize(editor);
            same = size && size === last ? same + 1 : 0;
            last = size;
            if (same >= STABLE_FRAMES || Date.now() >= until) resolve();
            else frame(check);
        };
        check();
    });
}
