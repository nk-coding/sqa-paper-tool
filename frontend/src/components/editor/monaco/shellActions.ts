/**
 * The project shell's parts of every editor: compile (Ctrl/Cmd+S, Ctrl/Cmd+Enter), forward search
 * (Ctrl/Cmd+Alt+Enter, the context menu and a glyph-margin button on the cursor's line) and the
 * diagnostics of the last build as markers.
 */
import type * as Monaco from "monaco-editor";
import type { Diagnostic } from "@/components/editor/context";
import type { MonacoApi } from "./types";

type Editor = Monaco.editor.IStandaloneCodeEditor;

export interface ShellActionOptions {
    compile(): void;
    /** Forward search from a 1-based line (+ column). */
    showInPdf(line: number, column: number): void;
    labels: { compile: string; showInPdf: string };
}

const GLYPH = "sqa-pdf-glyph";

function forwardSearchGlyph(monaco: MonacoApi, editor: Editor, label: string, show: (line: number) => void): Monaco.IDisposable {
    const glyphs = editor.createDecorationsCollection();
    const place = () => {
        const pos = editor.getPosition();
        glyphs.set(pos ? [{
            range: new monaco.Range(pos.lineNumber, 1, pos.lineNumber, 1),
            options: { glyphMarginClassName: GLYPH, glyphMarginHoverMessage: { value: label } },
        }] : []);
    };
    place();
    const subs = [
        editor.onDidChangeCursorPosition(place),
        editor.onMouseDown((e) => {
            const el = e.target.element;
            if (e.target.type !== monaco.editor.MouseTargetType.GUTTER_GLYPH_MARGIN || !el?.classList.contains(GLYPH)) return;
            const line = e.target.position?.lineNumber;
            if (line) show(line);
        }),
    ];
    return { dispose: () => (subs.forEach((s) => s.dispose()), glyphs.clear()) };
}

export function shellActions(monaco: MonacoApi, editor: Editor, opts: ShellActionOptions): Monaco.IDisposable[] {
    const { KeyMod, KeyCode } = monaco;
    const here = () => editor.getPosition() ?? { lineNumber: 1, column: 1 };
    return [
        editor.addAction({
            id: "sqa.compile",
            label: opts.labels.compile,
            keybindings: [KeyMod.CtrlCmd | KeyCode.KeyS, KeyMod.CtrlCmd | KeyCode.Enter],
            run: () => opts.compile(),
        }),
        editor.addAction({
            id: "sqa.showInPdf",
            label: opts.labels.showInPdf,
            keybindings: [KeyMod.CtrlCmd | KeyMod.Alt | KeyCode.Enter],
            contextMenuGroupId: "navigation",
            contextMenuOrder: 0,
            run: () => opts.showInPdf(here().lineNumber, here().column),
        }),
        forwardSearchGlyph(monaco, editor, opts.labels.showInPdf, (line) => opts.showInPdf(line, 1)),
    ];
}

const OWNER = "latex-build";

/** Build diagnostics of one file as whole-line markers (lines beyond the text are dropped). */
export function setBuildMarkers(monaco: MonacoApi, model: Monaco.editor.ITextModel, list: Diagnostic[]): void {
    const S = monaco.MarkerSeverity;
    const severity: Record<Diagnostic["severity"], Monaco.MarkerSeverity> = {
        error: S.Error, warning: S.Warning, badbox: S.Info, info: S.Info,
    };
    const lines = model.getLineCount();
    const markers = list
        .filter((d) => d.line && d.line <= lines)
        .map((d) => {
            const line = d.line!;
            const first = Math.max(1, model.getLineFirstNonWhitespaceColumn(line));
            return {
                severity: severity[d.severity], message: d.message, source: d.source,
                startLineNumber: line, startColumn: first, endLineNumber: line, endColumn: model.getLineMaxColumn(line),
            };
        });
    monaco.editor.setModelMarkers(model, OWNER, markers);
}
