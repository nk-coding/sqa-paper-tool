/**
 * Read-only Monaco for source text (ADR 2 §9: highlighting only, no language service): the language
 * of the file's name, else the one the stored format names, the cited lines marked, and a selection turned
 * into whole lines (a selection ending at column 1 of a line does not include that line).
 */
import type * as Monaco from "monaco-editor";
import { appMonoFont } from "@/components/editor/monaco/loader";
import { editorOptions, languageOf, type LanguageEntry } from "@/components/editor/monaco/options";
import type { MonacoApi } from "@/components/editor/monaco/types";
import type { LineSpan } from "@/lib/sources/address";
import type { SourceBrief } from "@/lib/sources/types";

/** The Monaco language of a source: by its file name as in the project editor (`file`: a path or name),
 *  else its format (`python`, `markdown`, …), plain text when both are unknown. */
export function monacoLanguage(api: MonacoApi | { languages: { getLanguages(): LanguageEntry[] } }, format: string | null | undefined, file?: string | null): string {
    const byName = file ? languageOf(file, api.languages.getLanguages()) : "plaintext";
    if (byName !== "plaintext") return byName;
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

/** The file name that tells a source's language: a code file's own, a web link's address. */
export function languageFile(source: Pick<SourceBrief, "kind" | "path" | "name" | "url">): string | null {
    if (source.kind === "code") return source.path ?? source.name;
    if (source.kind !== "web" || !source.url) return null;
    return source.url.replace(/[?#].*$/, "").replace(/^[a-z]+:\/\/[^/]*\/?/i, "") || null;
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
