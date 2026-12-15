/**
 * Editor support for .bib files: completion of entry types (with their required fields) and
 * field names, per-entry folding, and a hover on an entry key that tells whether the project
 * matched it to one of its related-work papers (`GET /api/projects/{id}/bib`). The pure
 * scanners (`detectBibCompletion`, `bibEntryEnd`, `bibKeysInLine`) are tested on their own.
 */
import type * as Monaco from "monaco-editor";

import type { EditorContext } from "@/components/editor/context";
import type { MonacoApi } from "@/components/editor/monaco/types";
import { i18n } from "@/i18n";

import { BIB_FIELDS, BIB_TYPES } from "./data/bibtex";
import { CITE_HOVER_TRUST, citeMarkdown, codeSpan, md } from "./hover";
import { latexProject, type LatexProject } from "./project";
import { toMonacoSnippet } from "./snippet";

const t = (key: string, named: Record<string, unknown> = {}) => i18n.global.t(`latex.${key}`, named);

export type BibCompletionSite = { kind: "type" | "field"; from: number; prefix: string };

const SPECIAL = new Set(["string", "preamble", "comment"]);

/** Brace depth at the end of `text`, counted from the last entry head (`@` at a line start). */
function depthSinceEntry(text: string): number {
    const head = Math.max(text.lastIndexOf("\n@"), text.startsWith("@") ? 0 : -1);
    if (head < 0) return 0;
    let depth = 0;
    let quoted = false; // a "…" value at the top level of the entry counts as one level deeper
    for (let i = head; i < text.length; i++) {
        const ch = text[i];
        if (ch === "\\") i++;
        else if (ch === '"' && depth === 1) quoted = !quoted;
        else if (ch === "{" || ch === "(") depth++;
        else if (ch === "}" || ch === ")") depth = Math.max(0, depth - 1);
    }
    return depth + (quoted ? 1 : 0);
}

/** What is typed at the end of `before` (the document up to the cursor): an entry type or a field name. */
export function detectBibCompletion(before: string): BibCompletionSite | null {
    const type = /@([A-Za-z]*)$/.exec(before);
    if (type) return { kind: "type", from: before.length - type[1].length - 1, prefix: type[1] };
    const name = /(?:^|\n|,)[ \t]*([A-Za-z]*)$/.exec(before);
    if (!name || depthSinceEntry(before) !== 1) return null;
    return { kind: "field", from: before.length - name[1].length, prefix: name[1] };
}

/** Offset of the delimiter that closes the entry opened at `open` (`{` or `(`), or -1. */
export function bibEntryEnd(text: string, open: number): number {
    const close = text[open] === "(" ? ")" : "}";
    let depth = 0;
    for (let i = open + 1; i < text.length; i++) {
        const ch = text[i];
        if (ch === "\\") i++;
        else if (ch === "{") depth++;
        else if (ch === "}" && depth > 0) depth--;
        else if (ch === close && depth === 0) return i;
    }
    return -1;
}

export interface BibKeySite { type: string; key: string; from: number; to: number }

/** Entry heads `@type{key` on one line of text (`offset` = position of the line). */
export function bibKeysInLine(line: string, offset = 0): BibKeySite[] {
    const out: BibKeySite[] = [];
    for (const m of line.matchAll(/@\s*([A-Za-z]+)\s*[{(]\s*([^,\s{}()"=#]+)/g)) {
        if (SPECIAL.has(m[1].toLowerCase())) continue;
        const from = offset + m.index! + m[0].length - m[2].length;
        out.push({ type: m[1].toLowerCase(), key: m[2], from, to: from + m[2].length });
    }
    return out;
}

/** The template of an entry type: `@type{key,` and its required fields. */
export function bibTypeTemplate(e: (typeof BIB_TYPES)[number]): string {
    if (e.fields === null) return e.name === "string" ? "@string{${name} = {${}}}" : `@${e.name}{\${}}`;
    return `@${e.name}{\${key},\n${e.fields.map((f) => `  ${f} = {\${}},`).join("\n")}\n}`;
}

// ---------------------------------------------------------------------------- providers

function bibCompletion(monaco: MonacoApi): Monaco.languages.CompletionItemProvider {
    const K = monaco.languages.CompletionItemKind;
    const snippet = monaco.languages.CompletionItemInsertTextRule.InsertAsSnippet;
    return {
        triggerCharacters: ["@"],
        provideCompletionItems(model, position, context) {
            const end = model.getOffsetAt(position);
            const start = Math.max(0, end - 20_000);
            const site = detectBibCompletion(model.getValue().slice(start, end));
            if (!site || (site.kind === "field" && !site.prefix && context.triggerKind !== monaco.languages.CompletionTriggerKind.Invoke)) {
                return { suggestions: [] };
            }
            const from = model.getPositionAt(start + site.from);
            const range = new monaco.Range(from.lineNumber, from.column, position.lineNumber, position.column);
            const suggestions = site.kind === "type"
                ? BIB_TYPES.map((e) => ({
                    label: `@${e.name}`, kind: e.fields === null ? K.Keyword : K.Class, detail: e.detail, range,
                    insertText: toMonacoSnippet(bibTypeTemplate(e)), insertTextRules: snippet,
                }))
                : BIB_FIELDS.map((f) => ({ label: f, kind: K.Property, range, insertText: toMonacoSnippet(`${f} = {\${}},`), insertTextRules: snippet }));
            return { suggestions };
        },
    };
}

const RELOAD_MS = 5_000;
let lastReload = 0;

/** The bibliography view changes when a .bib file is edited: refresh it now and then while hovering. */
function freshBib(project: LatexProject) {
    const now = Date.now();
    if (now - lastReload < RELOAD_MS) return project.loadBib();
    lastReload = now;
    return project.reloadBib();
}

/** The hover of an entry key; file paths and keys are file content, so they are escaped. */
export function bibKeyMarkdown(project: LatexProject, path: string, key: string): string {
    const entry = project.bibEntry(key);
    if (entry?.bib_path && entry.bib_path !== path) return `${codeSpan(key)} — ${md(t("bib.shadowed", { path: entry.bib_path }))}`;
    let status = t("bib.unmatched");
    if (entry?.source === "managed") status = t("bib.managed");
    else if (entry?.paper_id) status = t("bib.matched", { how: t(`bib.match.${entry.match ?? "other"}`) });
    return `*${md(status)}*\n\n${citeMarkdown(project, key, entry)}`;
}

/** .bib editors register their context here (the hover needs the project). */
const bibContexts = new Map<string, EditorContext>();

export function registerBibModel(model: Monaco.editor.ITextModel, ctx: EditorContext): Monaco.IDisposable {
    const uri = model.uri.toString();
    bibContexts.set(uri, ctx);
    return { dispose: () => bibContexts.delete(uri) };
}

function bibHover(): Monaco.languages.HoverProvider {
    return {
        async provideHover(model, position) {
            const ctx = bibContexts.get(model.uri.toString());
            if (!ctx) return null;
            const line = model.getLineContent(position.lineNumber);
            const site = bibKeysInLine(line).find((s) => position.column - 1 >= s.from && position.column - 1 <= s.to);
            if (!site) return null;
            const project = latexProject(ctx);
            await freshBib(project);
            const path = model.uri.path.replace(/^\/[^/]+\//, "");
            return {
                range: { startLineNumber: position.lineNumber, startColumn: site.from + 1, endLineNumber: position.lineNumber, endColumn: site.to + 1 },
                contents: [{ value: bibKeyMarkdown(project, path, site.key), isTrusted: CITE_HOVER_TRUST }],
            };
        },
    };
}

function bibFolding(): Monaco.languages.FoldingRangeProvider {
    return {
        provideFoldingRanges(model) {
            const text = model.getValue();
            const ranges: Monaco.languages.FoldingRange[] = [];
            for (const m of text.matchAll(/^[ \t]*@\s*[A-Za-z]+\s*[{(]/gm)) {
                const open = m.index! + m[0].length - 1;
                const end = bibEntryEnd(text, open);
                if (end < 0) continue;
                const start = model.getPositionAt(m.index!).lineNumber;
                const stop = model.getPositionAt(end).lineNumber;
                if (stop > start) ranges.push({ start, end: stop });
            }
            return ranges;
        },
    };
}

/** Completion, hover and folding for the `bibtex` language. */
export function registerBibProviders(monaco: MonacoApi, id: string): Monaco.IDisposable[] {
    return [
        monaco.languages.registerCompletionItemProvider(id, bibCompletion(monaco)),
        monaco.languages.registerHoverProvider(id, bibHover()),
        monaco.languages.registerFoldingRangeProvider(id, bibFolding()),
    ];
}
