/**
 * The `hylimo` Monaco language: HyLiMo's own Monarch grammar and language configuration from
 * `@hylimo/monaco-editor-support` (MIT, no runtime imports, a few kB). Registered by the Monaco
 * loader with the LaTeX languages, before any model exists, so a `.hyl` model is highlighted from
 * the start; the language server (completion, diagnostics, the diagram) loads with the first
 * diagram that opens (`HylimoEditor.vue`).
 */
import { languageConfiguration, monarchTokenProvider } from "@hylimo/monaco-editor-support";
import { LANGUAGE_IDS, type MonacoApi } from "../monaco/types";

export const HYLIMO_LANGUAGE = LANGUAGE_IDS.hylimo;

let registered = false;

export function registerHylimoLanguage(monaco: MonacoApi): void {
    if (registered) return;
    registered = true;
    monaco.languages.register({ id: HYLIMO_LANGUAGE, extensions: [".hyl"], aliases: ["HyLiMo", "SyncScript"] });
    monaco.languages.setMonarchTokensProvider(HYLIMO_LANGUAGE, monarchTokenProvider);
    monaco.languages.setLanguageConfiguration(HYLIMO_LANGUAGE, languageConfiguration);
}
