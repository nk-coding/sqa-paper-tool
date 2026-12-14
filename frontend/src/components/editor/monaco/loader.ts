/**
 * Lazy Monaco: the first editor that opens loads `setup.ts` (its own chunk), the LaTeX layer
 * (M2: languages registered once per page, contributions for every editor), HyLiMo's grammar, y-monaco and the
 * app-coloured themes (switching with the app theme). Later callers get the same promise.
 * Nothing here is in the shell's chunk: KaTeX, the parser and Monaco load with the first editor.
 */
import type { MonacoBinding } from "y-monaco";
import { i18n } from "@/i18n";
import type { EditorContribution, MonacoApi } from "./types";

export interface EditorKit {
    monaco: MonacoApi;
    MonacoBinding: typeof MonacoBinding;
    /** M2's contributions; null when the LaTeX layer failed to load (plain editor then). */
    latexContributions: EditorContribution | null;
}

let loading: Promise<EditorKit> | null = null;
let loaded: MonacoApi | null = null;

async function loadLatex(api: MonacoApi): Promise<EditorContribution | null> {
    try {
        const latex = await import("@/components/editor/latex");
        latex.registerLatexLanguages(api);
        return latex.latexContributions;
    } catch (err) {
        console.error("LaTeX layer for Monaco failed to load", err);
        return null;
    }
}

/** HyLiMo's grammar (a few kB); its language server loads with the first diagram, not here. */
async function loadHylimoLanguage(api: MonacoApi): Promise<void> {
    try {
        (await import("@/components/editor/hylimo/language")).registerHylimoLanguage(api);
    } catch (err) {
        console.error("HyLiMo grammar for Monaco failed to load", err);
    }
}

async function load(): Promise<EditorKit> {
    // Monaco's own strings (find widget, context menu) follow the app language at load time,
    // so the language pack comes first, before anything imports Monaco (y-monaco included).
    if (i18n.global.locale.value === "de") await import("monaco-editor/nls/lang/de.js");
    const [{ monaco }, theme] = await Promise.all([import("./setup"), import("./theme")]);
    const api = monaco as unknown as MonacoApi;
    const [latexContributions, yMonaco] = await Promise.all([loadLatex(api), import("y-monaco"), loadHylimoLanguage(api)]);
    theme.followAppTheme(api);
    loaded = api;
    return { monaco: api, MonacoBinding: yMonaco.MonacoBinding, latexContributions };
}

/** Monaco with everything an editor needs, loaded once per page. */
export function loadEditorKit(): Promise<EditorKit> {
    loading ??= load().catch((err) => {
        loading = null;
        throw err;
    });
    return loading;
}

/** Monaco, loaded once per page. */
export async function loadMonaco(): Promise<MonacoApi> {
    return (await loadEditorKit()).monaco;
}

/** Monaco if it is loaded already (any open editor implies it is), else null. */
export function monacoIfLoaded(): MonacoApi | null {
    return loaded;
}

const MONO_FALLBACK = 'ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, "Liberation Mono", "Courier New", monospace';

/** The app's monospace font stack (Tailwind `--font-mono`). */
export function appMonoFont(): string {
    return getComputedStyle(document.documentElement).getPropertyValue("--font-mono").trim() || MONO_FALLBACK;
}
