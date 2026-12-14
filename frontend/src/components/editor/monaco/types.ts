/**
 * Contract between the Monaco editor host (owner: M1), the LaTeX language layer (M2,
 * `@/components/editor/latex`) and the annotations layer (M3, `@/components/editor/annotations`).
 *
 * M1's CodeEditor creates one Monaco model per open text file (uri `sqa:/<projectId>/<path>`),
 * binds it to the file's Y.Text with y-monaco, and then applies every contribution once per
 * editor; it disposes what a contribution returns when the tab closes. Languages and global
 * providers are registered once per page by `registerLatexLanguages(monaco)` (M2), called from
 * M1's loader before the first editor is created.
 */
import type * as Monaco from "monaco-editor";
import type * as Y from "yjs";
import type { EditorContext, EditorFile } from "@/components/editor/context";

export type MonacoApi = typeof Monaco;

export interface ContributionArgs {
    monaco: MonacoApi;
    editor: Monaco.editor.IStandaloneCodeEditor;
    model: Monaco.editor.ITextModel;
    ctx: EditorContext;
    file: EditorFile;
    ytext: Y.Text;
    /** Resolves once `ytext` (and so the model) holds the server's text; until then the model is empty
     *  and positions decoded from the CRDT mean nothing. */
    synced: Promise<void>;
    /** True when the user may not change the text (role, generated file). */
    readOnly: boolean;
}

export type EditorContribution = (args: ContributionArgs) => Monaco.IDisposable[];

/** Monaco language ids: LaTeX and BibTeX registered by M2, HyLiMo by `hylimo/language.ts`. */
export const LANGUAGE_IDS = { latex: "latex", bibtex: "bibtex", hylimo: "hylimo" } as const;
