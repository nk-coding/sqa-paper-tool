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

export function applyReveal(editor: Editor, reveal: Reveal): void {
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
    editor.focus();
}

/** Line + column of an inverse search, the column found from the text around the PDF click. */
export function revealFromPdfText(model: Model, line: number, before: string, after: string): Reveal {
    if (line < 1 || line > model.getLineCount()) return { line };
    const column = before || after ? columnBySurroundingText(model.getLineContent(line), before, after) : null;
    return column === null ? { line } : { line, column };
}
