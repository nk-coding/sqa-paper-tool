/**
 * Autocompletion: commands, environments (with the matching \end), labels in \ref-like
 * commands, bibliography keys in \cite-like commands (comma lists, title/authors/year from
 * `GET /api/projects/{id}/bib`), project files in \input/\includegraphics, packages.
 * `detectCompletion` is the pure part: what is being typed at the end of the line prefix.
 */
import type * as Monaco from "monaco-editor";

import type { MonacoApi } from "@/components/editor/monaco/types";
import { i18n } from "@/i18n";

import { COMMANDS, PACKAGES } from "./data/commands";
import { ENVIRONMENTS, type EnvSpec } from "./data/environments";
import { docFor } from "./docs";
import { IMAGE_EXTS, authorsText, isTexPath, type LatexProject } from "./project";
import { toMonacoSnippet } from "./snippet";
import { CITE_COMMANDS, REF_COMMANDS } from "./structure";

export type CompletionSite =
    | { kind: "command"; from: number; prefix: string }
    | { kind: "environment"; from: number; prefix: string; closing: boolean }
    | { kind: "cite" | "ref"; cmd: string; from: number; prefix: string; existing: string[] }
    | { kind: "file"; cmd: string; from: number; prefix: string }
    | { kind: "package"; from: number; prefix: string };

const CITE = new Set(CITE_COMMANDS);
const REF = new Set(REF_COMMANDS);
const FILE_COMMANDS = new Set(["input", "include", "subfile", "includeonly", "includegraphics", "bibliography", "addbibresource"]);

/** True when the backslash at `i` starts a command (is not the second half of `\\`). */
function isCommandStart(text: string, i: number): boolean {
    let n = 0;
    for (let j = i - 1; j >= 0 && text[j] === "\\"; j--) n++;
    return n % 2 === 0;
}

/** What is being completed at the end of `before` (the line up to the cursor); null if nothing. */
export function detectCompletion(before: string): CompletionSite | null {
    const env = /\\(begin|end)\{([^{}\s]*)$/.exec(before);
    if (env && isCommandStart(before, env.index)) {
        return { kind: "environment", from: before.length - env[2].length, prefix: env[2], closing: env[1] === "end" };
    }
    const arg = /\\([a-zA-Z]+)\*?(?:\[[^\]]*\]){0,2}\{([^{}]*)$/.exec(before);
    if (arg && isCommandStart(before, arg.index)) return argumentSite(arg[1], arg[2], before.length);
    const cmd = /\\([a-zA-Z@]*)$/.exec(before);
    if (cmd && isCommandStart(before, cmd.index)) return { kind: "command", from: cmd.index, prefix: cmd[1] };
    return null;
}

function argumentSite(cmd: string, arg: string, end: number): CompletionSite | null {
    const parts = arg.split(",");
    const prefix = parts[parts.length - 1].trimStart();
    const from = end - prefix.length;
    const existing = parts.slice(0, -1).map((p) => p.trim()).filter(Boolean);
    if (CITE.has(cmd)) return { kind: "cite", cmd, from, prefix, existing };
    if (REF.has(cmd)) return { kind: "ref", cmd, from, prefix, existing };
    if (FILE_COMMANDS.has(cmd)) return { kind: "file", cmd, from, prefix };
    if (cmd === "usepackage" || cmd === "RequirePackage") return { kind: "package", from, prefix };
    return null;
}

/** The template inserted after `\begin{` for an environment: `name}`, its arguments, body and `\end{name}`. */
export function environmentTemplate(env: EnvSpec): string {
    return `${env.name}}${env.args ?? ""}\n\t${env.body ?? "${}"}\n\\end{${env.name}}`;
}

// ---------------------------------------------------------------------------- Monaco items

const t = (key: string) => i18n.global.t(`latex.${key}`);

type Item = Omit<Monaco.languages.CompletionItem, "range">;
type Kinds = typeof Monaco.languages.CompletionItemKind;

function snippetItem(label: string, template: string, kind: number, detail?: string, sortText?: string): Item {
    return {
        label, kind, detail, sortText, insertText: toMonacoSnippet(template),
        insertTextRules: 4 /* InsertAsSnippet */,
    };
}

let staticCommands: Item[] | null = null;

function commandItems(K: Kinds): Item[] {
    staticCommands ??= [
        ...COMMANDS.map((c) => snippetItem(`\\${c.name}`, c.snippet ?? `\\${c.name}`, c.math ? K.Constant : K.Keyword, c.pkg, `1${c.name}`)),
        ...ENVIRONMENTS.map((e) => snippetItem(`\\begin{${e.name}}`, `\\begin{${environmentTemplate(e)}`, K.Struct, e.pkg, `2${e.name}`)),
    ];
    return staticCommands;
}

function environmentItems(K: Kinds, closing: boolean): Item[] {
    return ENVIRONMENTS.map((e) => (closing
        ? { label: e.name, kind: K.Struct, detail: e.pkg, insertText: `${e.name}}` }
        : snippetItem(e.name, environmentTemplate(e), K.Struct, e.pkg)));
}

async function citeItems(K: Kinds, project: LatexProject, existing: string[]): Promise<Item[]> {
    const bib = await project.loadBib();
    return bib.filter((b) => !existing.includes(b.key)).map((b) => {
        const authors = authorsText(b.authors);
        return {
            label: { label: b.key, description: b.title ?? undefined },
            kind: K.Reference, insertText: b.key, filterText: `${b.key} ${b.title ?? ""} ${authors}`,
            detail: [authors, b.year].filter(Boolean).join(" · ") || undefined,
            documentation: [b.title, authors, b.venue, b.year].filter(Boolean).join("\n") || undefined,
        };
    });
}

function refItems(K: Kinds, project: LatexProject, existing: string[]): Item[] {
    return project.labels().filter((l) => !existing.includes(l.name)).map((l) => ({
        label: { label: l.name, description: `${l.path}:${l.line}` },
        kind: K.Variable, insertText: l.name, documentation: l.context || undefined,
    }));
}

function fileItems(K: Kinds, project: LatexProject, cmd: string): Item[] {
    const files = project.ctx.files.value.filter((f) => f.kind !== "folder");
    const item = (label: string): Item => ({ label, kind: K.File, insertText: label, detail: t("completion.file") });
    if (cmd === "includegraphics") return files.filter((f) => IMAGE_EXTS.some((e) => f.path.toLowerCase().endsWith(e))).map((f) => item(f.path));
    if (cmd === "bibliography") return files.filter((f) => f.path.endsWith(".bib")).map((f) => item(f.path.replace(/\.bib$/, "")));
    if (cmd === "addbibresource") return files.filter((f) => f.path.endsWith(".bib")).map((f) => item(f.path));
    return files.filter((f) => isTexPath(f.path)).map((f) => item(f.path.replace(/\.tex$/, "")));
}

function projectCommandItems(K: Kinds, project: LatexProject): Item[] {
    return Object.keys(project.macros()).map((name) => ({ label: name, kind: K.Function, insertText: name, detail: t("completion.project"), sortText: `0${name}` }));
}

export async function itemsFor(monaco: MonacoApi, site: CompletionSite, project: LatexProject): Promise<Item[]> {
    const K = monaco.languages.CompletionItemKind;
    switch (site.kind) {
        case "command": return [...projectCommandItems(K, project), ...commandItems(K)];
        case "environment": return environmentItems(K, site.closing);
        case "cite": return citeItems(K, project, site.existing);
        case "ref": return refItems(K, project, site.existing);
        case "file": return fileItems(K, project, site.cmd);
        case "package": return PACKAGES.map((p) => ({ label: p, kind: K.Module, insertText: p }));
    }
}

/** Range the item replaces: from the site to the cursor, plus an auto-closed `}` after an environment name. */
function siteRange(model: Monaco.editor.ITextModel, position: Monaco.Position, site: CompletionSite): Monaco.IRange {
    const after = model.getLineContent(position.lineNumber).slice(position.column - 1);
    let endColumn = position.column;
    if (site.kind === "environment") {
        const rest = /^[^{}\s]*\}?/.exec(after)![0];
        endColumn += rest.length;
    }
    return { startLineNumber: position.lineNumber, startColumn: site.from + 1, endLineNumber: position.lineNumber, endColumn };
}

export function latexCompletionProvider(monaco: MonacoApi): Monaco.languages.CompletionItemProvider {
    return {
        triggerCharacters: ["\\", "{", ",", "/"],
        async provideCompletionItems(model, position) {
            const doc = docFor(model);
            if (!doc) return { suggestions: [] };
            const before = model.getLineContent(position.lineNumber).slice(0, position.column - 1);
            const site = detectCompletion(before);
            if (!site) return { suggestions: [] };
            const range = siteRange(model, position, site);
            const items = await itemsFor(monaco, site, doc.project);
            return { suggestions: items.map((i) => ({ ...i, range })) };
        },
    };
}
