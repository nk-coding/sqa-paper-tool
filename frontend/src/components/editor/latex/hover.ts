/**
 * Hovers in LaTeX files (Monaco's markdown hover): the project paper behind a \cite key with an
 * "open in related work" link (a Monaco command that calls `ctx.openPaperItem`), and the
 * definition context of a \ref label. The KaTeX math preview is not a markdown hover — Monaco's
 * sanitiser strips KaTeX's inline styles — but a content widget (mathPreview.ts).
 */
import type * as Monaco from "monaco-editor";

import type { MonacoApi } from "@/components/editor/monaco/types";
import { i18n } from "@/i18n";

import { docFor } from "./docs";
import { authorsText, latexProjectById, type BibEntry, type LatexProject } from "./project";
import { splitKeys } from "./scan";
import type { KeySite } from "./structure";

const t = (key: string) => i18n.global.t(`latex.${key}`);

export const OPEN_PAPER_COMMAND = "sqa.latex.openPaper";

/** Markdown-escaped plain text. */
export const md = (s: string) => s.replace(/[\\`*_{}[\]()#+\-.!|<>~]/g, (c) => `\\${c}`);

/** A key as inline code; one holding a backtick (which would end the span) as escaped text. */
export const codeSpan = (s: string) => (s.includes("`") ? md(s) : `\`${s}\``);

/** The LaTeX and .bib hovers run only their own command, never a `command:` link from file content. */
export const CITE_HOVER_TRUST = { enabledCommands: [OPEN_PAPER_COMMAND] };

/** Keys of a cite/ref site; just the one under `pos` when hovering inside the argument. */
export function keysAt(site: KeySite, argText: string, pos: number): string[] {
    if (pos < site.argFrom || pos > site.argTo) return site.keys;
    const hit = splitKeys(argText).find((k) => pos >= site.argFrom + k.from && pos <= site.argFrom + k.to);
    return hit ? [hit.key] : site.keys;
}

export function citeMarkdown(project: LatexProject, key: string, entry: BibEntry | undefined): string {
    if (!entry) return `${codeSpan(key)} — ${md(t("hover.unknownKey"))}`;
    const lines = [`**${md(entry.title ?? key)}**`];
    const meta = [authorsText(entry.authors), entry.year, entry.venue].filter(Boolean).join(" · ");
    if (meta) lines.push(md(meta));
    if (entry.paper_ref) {
        const args = encodeURIComponent(JSON.stringify([project.ctx.projectId, entry.paper_ref]));
        lines.push(`[${md(t("hover.openInReader"))}](command:${OPEN_PAPER_COMMAND}?${args})`);
    }
    return lines.join("\n\n");
}

function refMarkdown(project: LatexProject, key: string): string {
    const label = project.labels().find((l) => l.name === key);
    if (!label) return `${codeSpan(key)} — ${md(t("hover.unknownLabel"))}`;
    return `${codeSpan(key)}\n\n${md(label.context || "…")}\n\n*${md(`${label.path}:${label.line}`)}*`;
}

const within = (s: { from: number; to: number }, pos: number) => pos >= s.from && pos <= s.to;

function rangeOf(model: Monaco.editor.ITextModel, from: number, to: number): Monaco.IRange {
    const a = model.getPositionAt(from);
    const b = model.getPositionAt(to);
    return { startLineNumber: a.lineNumber, startColumn: a.column, endLineNumber: b.lineNumber, endColumn: b.column };
}

export function latexHoverProvider(): Monaco.languages.HoverProvider {
    return {
        async provideHover(model, position) {
            const doc = docFor(model);
            if (!doc) return null;
            const pos = model.getOffsetAt(position);
            const s = doc.structure;
            const site = s.cites.find((c) => within(c, pos)) ?? s.refs.find((r) => within(r, pos));
            if (!site) return null;
            const isCite = s.cites.includes(site);
            const keys = keysAt(site, model.getValueInRange(rangeOf(model, site.argFrom, site.argTo)), pos);
            if (isCite) await doc.project.loadBib();
            const contents = keys.map((key) => ({
                value: isCite ? citeMarkdown(doc.project, key, doc.project.bibEntry(key)) : refMarkdown(doc.project, key),
                isTrusted: CITE_HOVER_TRUST,
            }));
            return { range: rangeOf(model, site.from, site.to), contents };
        },
    };
}

/** The command behind "open in related work" links (registered once per page). */
export function registerOpenPaperCommand(monaco: MonacoApi): Monaco.IDisposable {
    return monaco.editor.registerCommand(OPEN_PAPER_COMMAND, (_accessor, projectId: unknown, paperRef: unknown) => {
        if (typeof projectId === "string" && typeof paperRef === "string") latexProjectById(projectId)?.ctx.openPaperItem(paperRef);
    });
}
