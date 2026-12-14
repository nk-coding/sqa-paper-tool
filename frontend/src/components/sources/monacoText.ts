/**
 * Read-only Monaco for source text (ADR 2 §9: highlighting only, no language service): the language
 * a code source's format names when Monaco knows it, the cited lines marked, and a selection turned
 * into whole lines (a selection ending at column 1 of a line does not include that line).
 */
import type * as Monaco from "monaco-editor";
import { appMonoFont } from "@/components/editor/monaco/loader";
import { editorOptions } from "@/components/editor/monaco/options";
import type { MonacoApi } from "@/components/editor/monaco/types";
import type { LineSpan } from "@/lib/sources/address";
import "./sources.css";

/** The Monaco language for a source format (`python`, `markdown`, …), plain text when unknown. */
export function monacoLanguage(api: MonacoApi | { languages: { getLanguages(): { id: string }[] } }, format: string | null | undefined): string {
    const id = String(format ?? "").toLowerCase();
    return id && api.languages.getLanguages().some((l) => l.id === id) ? id : "plaintext";
}

/** The whole lines a selection covers, or null for a caret. */
export function selectedLines(sel: { startLineNumber: number; endLineNumber: number; endColumn: number; isEmpty(): boolean }): LineSpan | null {
    if (sel.isEmpty()) return null;
    const end = sel.endColumn === 1 && sel.endLineNumber > sel.startLineNumber ? sel.endLineNumber - 1 : sel.endLineNumber;
    return { start: sel.startLineNumber, end };
}

export function viewerOptions(readOnly: boolean, readOnlyMessage: string, ariaLabel: string): Monaco.editor.IStandaloneEditorConstructionOptions {
    return {
        ...editorOptions(appMonoFont(), readOnly, readOnlyMessage),
        glyphMargin: false,
        folding: !readOnly,
        contextmenu: false,
        quickSuggestions: false,
        suggestOnTriggerCharacters: false,
        wordBasedSuggestions: "off",
        links: false,
        ariaLabel,
    };
}

/** Whole-line decorations of a cited span (`prev`: the span before a newer version changed it). */
export function citedDecorations(span: LineSpan | null, prev = false): Monaco.editor.IModelDeltaDecoration[] {
    if (!span) return [];
    const extra = prev ? " src-prev" : "";
    return [{
        range: { startLineNumber: span.start, startColumn: 1, endLineNumber: span.end, endColumn: 1 },
        options: { isWholeLine: true, className: `src-cited-line${extra}`, linesDecorationsClassName: `src-cited-gutter${extra}` },
    }];
}
