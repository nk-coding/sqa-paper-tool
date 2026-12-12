/**
 * Structure-driven Monaco providers for LaTeX: folding (environments, sections up to the next
 * heading of the same or a higher level, `% region` … `% endregion` markers) and document
 * symbols (Ctrl+Shift+O: sections nested by level, floats under their section). Both read the
 * last parse of the document and refresh when a new parse arrives.
 */
import type * as Monaco from "monaco-editor";

import type { MonacoApi } from "@/components/editor/monaco/types";

import { docFor } from "./docs";
import type { LatexStructure } from "./structure";

export interface LineView {
    lineAt(offset: number): number; // 1-based
    text(line: number): string;
    lineCount: number;
}

export interface Fold { start: number; end: number; kind?: "region" }

function envFolds(s: LatexStructure, v: LineView): Fold[] {
    return s.envs
        .map((e) => ({ start: v.lineAt(e.from), end: v.lineAt(e.endFrom) - 1 }))
        .filter((f) => f.end > f.start);
}

/** A section folds up to the next heading of the same or a higher level (or \end{document}), without trailing blank lines. */
function sectionFolds(s: LatexStructure, v: LineView): Fold[] {
    const docEnd = s.envs.find((e) => e.name === "document")?.endFrom;
    const lastLine = docEnd === undefined ? v.lineCount + 1 : v.lineAt(docEnd);
    return s.sections.flatMap((sec, i) => {
        const next = s.sections.slice(i + 1).find((n) => n.level <= sec.level);
        const start = v.lineAt(sec.from);
        let end = Math.min(next ? v.lineAt(next.from) : lastLine, lastLine) - 1;
        while (end > start && !v.text(end).trim()) end--;
        return end > start ? [{ start, end }] : [];
    });
}

function regionFolds(v: LineView): Fold[] {
    const stack: number[] = [];
    const out: Fold[] = [];
    for (let n = 1; n <= v.lineCount; n++) {
        const line = v.text(n);
        if (/^\s*%\s*#?region\b/.test(line)) stack.push(n);
        else if (/^\s*%\s*#?endregion\b/.test(line) && stack.length) out.push({ start: stack.pop()!, end: n, kind: "region" });
    }
    return out;
}

export function latexFolds(s: LatexStructure, v: LineView): Fold[] {
    return [...sectionFolds(s, v), ...envFolds(s, v), ...regionFolds(v)];
}

function lineView(model: Monaco.editor.ITextModel): LineView {
    return { lineAt: (o) => model.getPositionAt(o).lineNumber, text: (n) => model.getLineContent(n), lineCount: model.getLineCount() };
}

/** Fires when any document gets a new parse (folding and symbols follow it). */
function structureEvent(): { event: Monaco.IEvent<unknown>; fire(): void } {
    const listeners = new Set<(e: unknown) => void>();
    return {
        event: (fn) => {
            listeners.add(fn);
            return { dispose: () => listeners.delete(fn) };
        },
        fire: () => listeners.forEach((fn) => fn(undefined)),
    };
}

export const structureChanged = structureEvent();

function foldingProvider(monaco: MonacoApi): Monaco.languages.FoldingRangeProvider {
    return {
        onDidChange: structureChanged.event as Monaco.IEvent<Monaco.languages.FoldingRangeProvider>,
        provideFoldingRanges(model) {
            const doc = docFor(model);
            if (!doc) return [];
            return latexFolds(doc.structure, lineView(model)).map((f) => ({
                start: f.start, end: f.end, kind: f.kind ? monaco.languages.FoldingRangeKind.Region : undefined,
            }));
        },
    };
}

type Symbol = Monaco.languages.DocumentSymbol;

function symbolsOf(monaco: MonacoApi, model: Monaco.editor.ITextModel, s: LatexStructure): Symbol[] {
    const K = monaco.languages.SymbolKind;
    const range = (from: number, to: number) => monaco.Range.fromPositions(model.getPositionAt(from), model.getPositionAt(to));
    const v = lineView(model);
    const folds = new Map(sectionFolds(s, v).map((f) => [f.start, f.end]));
    const items = [
        ...s.sections.map((sec) => {
            const startLine = v.lineAt(sec.from);
            const endLine = folds.get(startLine) ?? startLine;
            const end = Math.max(sec.to, model.getOffsetAt({ lineNumber: endLine, column: model.getLineMaxColumn(endLine) }));
            return { level: sec.level, from: sec.from, symbol: {
                name: sec.title || `\\${sec.cmd}`, detail: `\\${sec.cmd}${sec.starred ? "*" : ""}`, kind: K.Namespace, tags: [],
                range: range(sec.from, end), selectionRange: range(sec.from, sec.to), children: [],
            } as Symbol };
        }),
        ...s.floats.map((f) => ({ level: 99, from: f.from, symbol: {
            name: f.caption || f.label || f.env, detail: f.env, kind: f.env.startsWith("table") ? K.Array : K.Object, tags: [],
            range: range(f.from, f.to), selectionRange: range(f.from, Math.min(f.to, f.from + 7 + f.env.length)), children: [],
        } as Symbol })),
    ].sort((a, b) => a.from - b.from);
    const roots: Symbol[] = [];
    const stack: { level: number; symbol: Symbol }[] = [];
    for (const it of items) {
        while (stack.length && stack[stack.length - 1].level >= it.level) stack.pop();
        (stack.length ? stack[stack.length - 1].symbol.children! : roots).push(it.symbol);
        if (it.level < 99) stack.push(it);
    }
    return roots;
}

function symbolProvider(monaco: MonacoApi): Monaco.languages.DocumentSymbolProvider {
    return {
        displayName: "LaTeX",
        provideDocumentSymbols(model) {
            const doc = docFor(model);
            return doc ? symbolsOf(monaco, model, doc.structure) : [];
        },
    };
}

export function registerOutlineProviders(monaco: MonacoApi, id: string): Monaco.IDisposable[] {
    return [
        monaco.languages.registerFoldingRangeProvider(id, foldingProvider(monaco)),
        monaco.languages.registerDocumentSymbolProvider(id, symbolProvider(monaco)),
    ];
}
