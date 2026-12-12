/**
 * Typing helpers of a LaTeX editor: `\begin{x}` + `}` inserts the matching `\end{x}` (unless it
 * already follows), Ctrl/Cmd+B and Ctrl/Cmd+I wrap the selection in \textbf/\textit (comment
 * toggling is Monaco's Ctrl+/ on the language's `%`), and the cursor is reported to the project
 * index so the outline can mark the current section. The shortcut list is in docs/guide/writing.md.
 */
import type * as Monaco from "monaco-editor";

import type { ContributionArgs, MonacoApi } from "@/components/editor/monaco/types";
import { i18n } from "@/i18n";

import type { LatexDoc } from "./docs";

/** True when `\end{name}` already follows in `rest` before any new `\begin{name}`. */
export function alreadyClosed(rest: string, name: string): boolean {
    const end = rest.indexOf(`\\end{${name}}`);
    const begin = rest.indexOf(`\\begin{${name}}`);
    return end >= 0 && (begin < 0 || end < begin);
}

/**
 * After `}` was typed: the text to insert at the cursor to close the environment opened on
 * this line, and where the cursor goes in it; null when nothing is to be closed.
 */
export function environmentClosing(lineBefore: string, rest: string, unit: string): { text: string; caret: number } | null {
    const m = /\\begin\{([A-Za-z@*]+)\}$/.exec(lineBefore);
    if (!m || alreadyClosed(rest, m[1])) return null;
    const indent = /^\s*/.exec(lineBefore)![0];
    const inner = `\n${indent}${unit}`;
    return { text: `${inner}\n${indent}\\end{${m[1]}}`, caret: inner.length };
}

function closeEnvironment(monaco: MonacoApi, editor: Monaco.editor.IStandaloneCodeEditor, model: Monaco.editor.ITextModel): void {
    const pos = editor.getPosition();
    if (!pos || editor.getSelections()?.length !== 1) return;
    const before = model.getLineContent(pos.lineNumber).slice(0, pos.column - 1);
    const offset = model.getOffsetAt(pos);
    const rest = model.getValueInRange(monaco.Range.fromPositions(pos, model.getPositionAt(offset + 20_000)));
    const opts = model.getOptions();
    const close = environmentClosing(before, rest, opts.insertSpaces ? " ".repeat(opts.indentSize) : "\t");
    if (!close) return;
    const at = { startLineNumber: pos.lineNumber, startColumn: pos.column, endLineNumber: pos.lineNumber, endColumn: pos.column };
    editor.executeEdits("latex.closeEnvironment", [{ range: at, text: close.text }]);
    const caret = model.getPositionAt(offset + close.caret);
    editor.setPosition(caret);
}

/** Wrap every selection in `\cmd{…}` (an empty selection gets `\cmd{}` with the cursor inside). */
function wrapWith(editor: Monaco.editor.IStandaloneCodeEditor, cmd: string): void {
    const model = editor.getModel();
    const selections = editor.getSelections();
    if (!model || !selections || editor.getRawOptions().readOnly) return;
    const open = `\\${cmd}{`;
    const spans = selections.map((s) => [model.getOffsetAt(s.getStartPosition()), model.getOffsetAt(s.getEndPosition())]).sort((a, b) => a[0] - b[0]);
    const edits = spans.flatMap(([from, to]) => [
        { range: rangeAt(model, from), text: open },
        { range: rangeAt(model, to), text: "}" },
    ]);
    editor.executeEdits(`latex.${cmd}`, edits);
    editor.setSelections(spans.map(([from, to], i) => {
        const shift = i * (open.length + 1) + open.length;
        const a = model.getPositionAt(from + shift);
        const b = model.getPositionAt(to + shift);
        return { selectionStartLineNumber: a.lineNumber, selectionStartColumn: a.column, positionLineNumber: b.lineNumber, positionColumn: b.column };
    }));
}

function rangeAt(model: Monaco.editor.ITextModel, offset: number): Monaco.IRange {
    const p = model.getPositionAt(offset);
    return { startLineNumber: p.lineNumber, startColumn: p.column, endLineNumber: p.lineNumber, endColumn: p.column };
}

export function editingContribution({ monaco, editor, model, ctx, file }: ContributionArgs, doc: LatexDoc | null): Monaco.IDisposable[] {
    const { KeyMod, KeyCode } = monaco;
    const t = (key: string) => i18n.global.t(`latex.${key}`);
    const out: Monaco.IDisposable[] = [
        // `onDidType` (local typing only, not remote edits) exists on every code editor but is not in the public typings.
        (editor as unknown as { onDidType(fn: (text: string) => void): Monaco.IDisposable }).onDidType((text) => {
            if (text === "}" && !editor.getRawOptions().readOnly) closeEnvironment(monaco, editor, model);
        }),
        editor.addAction({
            id: "sqa.latex.bold", label: t("actions.bold"), keybindings: [KeyMod.CtrlCmd | KeyCode.KeyB],
            precondition: "!editorReadonly", run: () => wrapWith(editor, "textbf"),
        }),
        editor.addAction({
            id: "sqa.latex.italic", label: t("actions.italic"), keybindings: [KeyMod.CtrlCmd | KeyCode.KeyI],
            precondition: "!editorReadonly", run: () => wrapWith(editor, "textit"),
        }),
    ];
    if (doc) {
        const report = () => {
            const pos = editor.getPosition();
            const active = editor.hasTextFocus() || ctx.activeFileId.value === file.id;
            if (pos && active) doc.project.setCursor(file.id, model.getOffsetAt(pos));
        };
        out.push(editor.onDidChangeCursorPosition(report), editor.onDidFocusEditorText(report));
    }
    return out;
}
