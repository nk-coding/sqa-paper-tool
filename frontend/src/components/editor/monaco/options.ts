/**
 * How every project editor looks and behaves (VS Code-light): line numbers, folding, word wrap,
 * indentation guides (the active block's highlighted), no minimap, no bracket-pair colours or guides,
 * smooth scrolling, the app's mono font, a thin glyph margin for the forward-search button and
 * annotation markers, scrollbars like the app's bar.
 */
import type * as Monaco from "monaco-editor";
import { LANGUAGE_IDS } from "./types";

export function editorOptions(fontFamily: string, readOnly: boolean, readOnlyMessage: string): Monaco.editor.IStandaloneEditorConstructionOptions {
    return {
        automaticLayout: true,
        readOnly,
        readOnlyMessage: { value: readOnlyMessage },
        domReadOnly: false,
        fontFamily,
        fontSize: 13,
        lineHeight: 20,
        padding: { top: 8, bottom: 8 },
        wordWrap: "on",
        wrappingIndent: "same",
        lineNumbers: "on",
        lineNumbersMinChars: 3,
        lineDecorationsWidth: 6,
        glyphMargin: true,
        folding: true,
        showFoldingControls: "mouseover",
        minimap: { enabled: false },
        bracketPairColorization: { enabled: false },
        guides: { indentation: true, highlightActiveIndentation: true, bracketPairs: false },
        matchBrackets: "near",
        smoothScrolling: true,
        cursorSmoothCaretAnimation: "off",
        cursorBlinking: "smooth",
        renderLineHighlight: "line",
        renderLineHighlightOnlyWhenFocus: false,
        overviewRulerLanes: 0,
        hideCursorInOverviewRuler: true,
        overviewRulerBorder: false,
        scrollBeyondLastLine: false,
        scrollbar: { verticalScrollbarSize: 10, horizontalScrollbarSize: 10, useShadows: false, alwaysConsumeMouseWheel: false },
        fixedOverflowWidgets: true,
        unicodeHighlight: { ambiguousCharacters: false, invisibleCharacters: false },
        occurrencesHighlight: "off",
        selectionHighlight: true,
        stickyScroll: { enabled: false },
        contextmenu: true,
        // The context menu in the page, not a shadow root: monaco.css can then draw it like the app's menus.
        useShadowDOM: false,
        // The default only: CodeEditor detects each file's own indentation once its text has synced.
        tabSize: 2,
        insertSpaces: true,
        detectIndentation: false,
        find: { addExtraSpaceOnTop: false, seedSearchStringFromSelection: "selection", autoFindInSelection: "never" },
        ariaLabel: "",
    };
}

/** What `monaco.languages.getLanguages()` tells about a registered language. */
export interface LanguageEntry {
    id: string;
    extensions?: string[];
    filenames?: string[];
}

/**
 * Monaco language of a project file: our own `latex`, `bibtex` and `hylimo` (registered by the loader) first, then any language
 * registered with Monaco (all from `setup.ts`) by file name (`Dockerfile`) or by the longest matching extension (`.d.ts` before `.ts`), else plain text.
 */
export function languageOf(path: string, registered: readonly LanguageEntry[] = []): string {
    if (/\.bib$/i.test(path)) return LANGUAGE_IDS.bibtex;
    if (/\.hyl$/i.test(path)) return LANGUAGE_IDS.hylimo;
    if (/\.drawio$/i.test(path)) return "xml";
    // Monaco takes these for Objective-C and F#, which are rarer beside a paper.
    if (/\.m$/i.test(path)) return "matlab";
    if (/\.mli?$/i.test(path)) return "ocaml";
    if (/\.(tex|ltx|sty|cls|bbx|cbx|dtx|ins|def|clo)$/i.test(path)) return LANGUAGE_IDS.latex;
    const name = (path.split("/").pop() ?? path).toLowerCase();
    let best: { id: string; length: number } | undefined;
    for (const lang of registered) {
        if (lang.filenames?.some((f) => f.toLowerCase() === name)) return lang.id;
        for (const ext of lang.extensions ?? []) {
            const e = ext.toLowerCase();
            if (name.endsWith(e) && name.length > e.length && (!best || e.length > best.length)) best = { id: lang.id, length: e.length };
        }
    }
    return best?.id ?? "plaintext";
}

/** The model uri of a project file: `sqa:/<projectId>/<path>`. */
export function modelUri(monaco: { Uri: typeof Monaco.Uri }, projectId: string, path: string): Monaco.Uri {
    return monaco.Uri.from({ scheme: "sqa", path: `/${projectId}/${path}` });
}
