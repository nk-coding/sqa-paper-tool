/** Inserting a palette symbol at the cursor of a Monaco editor: inside math as is, outside wrapped in `$…$`. */
import type * as Monaco from "monaco-editor";

import type { MathSymbol } from "./data/symbols";
import { docFor } from "./docs";
import { toMonacoSnippet } from "./snippet";

/**
 * What to insert for `symbol`: a snippet template for symbols with arguments, else plain
 * text (a space after a control word that the next letter would otherwise continue).
 * Outside math the result is wrapped in `$…$`.
 */
export function symbolInsertion(symbol: MathSymbol, math: boolean, next: string): { template: string } | { text: string } {
    const wrap = (s: string) => (math ? s : `$${s}$`);
    if (symbol.snippet) return { template: wrap(symbol.snippet) };
    const spaced = math && /^[a-zA-Z]/.test(next) && /\\[a-zA-Z]+$/.test(symbol.cmd);
    return { text: wrap(spaced ? `${symbol.cmd} ` : symbol.cmd) };
}

interface SnippetController { insert(template: string): void }

/** Insert `symbol` over the selection of `editor` (snippets: Tab moves through their fields). */
export function insertSymbol(editor: Monaco.editor.IStandaloneCodeEditor, symbol: MathSymbol): boolean {
    const model = editor.getModel();
    const sel = editor.getSelection();
    if (!model || !sel || editor.getRawOptions().readOnly) return false;
    const from = model.getOffsetAt(sel.getStartPosition());
    const next = model.getValueInRange({ startLineNumber: sel.endLineNumber, startColumn: sel.endColumn, endLineNumber: sel.endLineNumber, endColumn: sel.endColumn + 1 });
    const ins = symbolInsertion(symbol, docFor(model)?.inMath(from) ?? false, next);
    editor.focus();
    if ("template" in ins) {
        editor.getContribution<SnippetController & Monaco.editor.IEditorContribution>("snippetController2")?.insert(toMonacoSnippet(ins.template));
    } else {
        editor.executeEdits("latex.symbol", [{ range: sel, text: ins.text, forceMoveMarkers: true }]);
        const end = model.getPositionAt(from + ins.text.length);
        editor.setSelection({ startLineNumber: end.lineNumber, startColumn: end.column, endLineNumber: end.lineNumber, endColumn: end.column });
        editor.revealPosition(end);
    }
    return true;
}
