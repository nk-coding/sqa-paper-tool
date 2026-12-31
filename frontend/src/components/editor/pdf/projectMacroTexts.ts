/** What a project's own macros print, from its LaTeX index (computed once per state of the index). */
import type { EditorSession } from "../shell/session";
import { latexProject } from "../latex/project";
import { macroTexts, type MacroTexts } from "./selectionSource";

const cache = new WeakMap<object, MacroTexts>();
const NONE: MacroTexts = new Map();

export function projectMacroTexts(session: Pick<EditorSession, "ctx"> | null): MacroTexts {
    if (!session) return NONE;
    const files = latexProject(session.ctx).entries.value;
    let texts = cache.get(files);
    if (!texts) cache.set(files, (texts = macroTexts([...files.values()].flatMap((f) => f.structure.macros))));
    return texts;
}
