/**
 * How every project editor looks and behaves (VS Code-light): line numbers, folding, word wrap,
 * no minimap, no bracket-pair colours, smooth scrolling, the app's mono font, a thin glyph margin
 * for the forward-search button and annotation markers, scrollbars like the app's bar.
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
        guides: { indentation: false, bracketPairs: false },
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
        tabSize: 2,
        insertSpaces: true,
        detectIndentation: false,
        find: { addExtraSpaceOnTop: false, seedSearchStringFromSelection: "selection", autoFindInSelection: "never" },
        ariaLabel: "",
    };
}

/** Monaco language of a project file (M2 registers `latex` and `bibtex`). */
export function languageOf(path: string): string {
    if (/\.bib$/i.test(path)) return LANGUAGE_IDS.bibtex;
    if (/\.(tex|ltx|sty|cls|bbx|cbx|dtx|ins|def|clo)$/i.test(path)) return LANGUAGE_IDS.latex;
    return "plaintext";
}

/** The model uri of a project file: `sqa:/<projectId>/<path>`. */
export function modelUri(monaco: { Uri: typeof Monaco.Uri }, projectId: string, path: string): Monaco.Uri {
    return monaco.Uri.from({ scheme: "sqa", path: `/${projectId}/${path}` });
}
