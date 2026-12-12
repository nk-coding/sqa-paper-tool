/**
 * LaTeX and BibTeX on Monaco (stream M2). M1's loader calls {@link registerLatexLanguages} once
 * per page (languages, Monarch grammars, configurations, global providers and commands); its
 * CodeEditor applies {@link latexContributions} to every editor (per-editor parse state, typing
 * helpers, math preview, spell markers, image paste/drop, outline cursor).
 *
 * Licences: only MIT code is used (monaco-editor, @unified-latex/*, KaTeX); the grammars and the
 * completion data were written for this project. No Overleaf / codemirror-lang-latex code, no
 * LaTeX Workshop data/packages JSON. Spelling dictionaries stay on the server (spellcheck.ts).
 *
 * Shell components import the light modules directly (`latex/OutlinePanel.vue`,
 * `latex/SymbolPalette.vue`, `latex/spellLang`) so KaTeX and the parser stay in this lazy chunk.
 */
import type * as Monaco from "monaco-editor";

import { LANGUAGE_IDS, type ContributionArgs, type EditorContribution, type MonacoApi } from "@/components/editor/monaco/types";

import { registerBibModel, registerBibProviders } from "./bib";
import { latexCompletionProvider } from "./completion";
import { attachDoc } from "./docs";
import { editingContribution } from "./editing";
import { evidenceDropContribution } from "./evidenceDrop";
import { figureContribution } from "./figures";
import { bibtexConfiguration, bibtexGrammar, latexConfiguration, latexGrammar } from "./grammar";
import { latexHoverProvider, registerOpenPaperCommand } from "./hover";
import { mathPreviewContribution } from "./mathPreview";
import { registerOutlineProviders, structureChanged } from "./outlineProviders";
import { registerAddWordCommand, spellCodeActionProvider, spellContribution } from "./spellcheck";
import "./latex.css";

export { latexProject, latexProjectById } from "./project";
export type { LatexStructure } from "./structure";
export { SPELL_LANGS, setSpellLanguage, spellLanguage, type SpellLang } from "./spellLang";
export { insertSymbol } from "./symbols";
export { docFor } from "./docs";

/** LaTeX documents (prose: spell checking, figure paste), not .bib/.sty/.cls. */
export const isLatexDocument = (path: string): boolean => /\.(tex|ltx)$/i.test(path);

let registered: Monaco.IDisposable[] | null = null;

/** Languages, grammars and global providers; idempotent (one registration per page). */
export function registerLatexLanguages(monaco: MonacoApi): void {
    if (registered) return;
    const { latex, bibtex } = LANGUAGE_IDS;
    monaco.languages.register({ id: latex, extensions: [".tex", ".ltx", ".sty", ".cls", ".dtx", ".ins"], aliases: ["LaTeX", "latex"] });
    monaco.languages.register({ id: bibtex, extensions: [".bib"], aliases: ["BibTeX", "bibtex"] });
    registered = [
        monaco.languages.setMonarchTokensProvider(latex, latexGrammar),
        monaco.languages.setMonarchTokensProvider(bibtex, bibtexGrammar),
        monaco.languages.setLanguageConfiguration(latex, latexConfiguration),
        monaco.languages.setLanguageConfiguration(bibtex, bibtexConfiguration),
        monaco.languages.registerCompletionItemProvider(latex, latexCompletionProvider(monaco)),
        monaco.languages.registerHoverProvider(latex, latexHoverProvider()),
        monaco.languages.registerCodeActionProvider(latex, spellCodeActionProvider(), { providedCodeActionKinds: ["quickfix"] }),
        ...registerOutlineProviders(monaco, latex),
        ...registerBibProviders(monaco, bibtex),
        registerOpenPaperCommand(monaco),
        registerAddWordCommand(monaco),
    ];
}

const disposable = (fn: () => void): Monaco.IDisposable => ({ dispose: fn });

/** Everything a LaTeX/BibTeX editor gets; nothing for other files. */
export const latexContributions: EditorContribution = (args: ContributionArgs) => {
    const { model, ctx, file } = args;
    const language = model.getLanguageId();
    if (language === LANGUAGE_IDS.bibtex) return [registerBibModel(model, ctx)];
    if (language !== LANGUAGE_IDS.latex) return [];
    const held = attachDoc(model, ctx, file);
    const doc = held.doc;
    const out: Monaco.IDisposable[] = [
        disposable(doc.onStructure(() => structureChanged.fire())),
        ...editingContribution(args, doc),
        ...mathPreviewContribution(args, doc),
    ];
    if (isLatexDocument(file.path)) out.push(...spellContribution(args), ...figureContribution(args), ...evidenceDropContribution(args));
    out.push(held); // last: the others may still read the document while disposing
    return out;
};
