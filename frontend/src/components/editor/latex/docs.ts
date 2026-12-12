/**
 * One LaTeX document open in Monaco: its model, the editor context, and the latest parse
 * (`LatexStructure`, offsets kept current across edits). The parse runs in the worker after a
 * pause in typing; edits made meanwhile are mapped over the result. Every parse is published to
 * the project index (outline, labels, macros). Global providers (completion, hover, folding,
 * symbols) find the document of a model with {@link docFor}; editors share a document per model.
 */
import type * as Monaco from "monaco-editor";

import type { EditorContext, EditorFile } from "@/components/editor/context";

import { parseLatex } from "./parseClient";
import { latexProject, type LatexProject } from "./project";
import { emptyStructure, mapStructure, type LatexStructure } from "./structure";

type Change = Pick<Monaco.editor.IModelContentChange, "rangeOffset" | "rangeLength" | "text">;

/**
 * Map an offset through one content-change event (changes as Monaco reports them: descending,
 * each relative to the text before the event). Positions inside a replaced range go to its
 * start (`assoc` < 0) or past the inserted text (`assoc` > 0).
 */
export function mapOffset(changes: readonly Change[], pos: number, assoc: number): number {
    for (const c of changes) {
        const end = c.rangeOffset + c.rangeLength;
        if (pos < c.rangeOffset || (pos === c.rangeOffset && assoc < 0 && c.rangeLength === 0)) continue;
        if (pos > end) pos += c.text.length - c.rangeLength;
        else pos = assoc < 0 ? c.rangeOffset : c.rangeOffset + c.text.length;
    }
    return pos;
}

export function mapThroughEvents(s: LatexStructure, events: readonly (readonly Change[])[], length: number): LatexStructure {
    for (const changes of events) {
        const first = Math.min(...changes.map((c) => c.rangeOffset));
        s = mapStructure(s, (p, a) => mapOffset(changes, p, a), length, Number.isFinite(first) ? first : 0);
    }
    return s;
}

const debounceFor = (length: number) => (length > 60_000 ? 700 : length > 15_000 ? 450 : 250);

export class LatexDoc {
    readonly model: Monaco.editor.ITextModel;
    readonly ctx: EditorContext;
    readonly file: EditorFile;
    readonly project: LatexProject;
    structure: LatexStructure;
    /** Bumped on every new parse (cheap change check for listeners). */
    version = 0;
    private listeners = new Set<() => void>();
    private timer: ReturnType<typeof setTimeout> | null = null;
    private inflight: Monaco.editor.IModelContentChange[][] | null = null;
    private rerun = false;
    private disposed = false;
    private readonly sub: Monaco.IDisposable;

    constructor(model: Monaco.editor.ITextModel, ctx: EditorContext, file: EditorFile) {
        this.model = model;
        this.ctx = ctx;
        this.file = file;
        this.project = latexProject(ctx);
        this.structure = emptyStructure(model.getValueLength());
        this.sub = model.onDidChangeContent((e) => this.onChange(e.changes));
        this.schedule(0);
    }

    private onChange(changes: Monaco.editor.IModelContentChange[]): void {
        this.structure = mapThroughEvents(this.structure, [changes], this.model.getValueLength());
        this.inflight?.push(changes);
        this.schedule(debounceFor(this.model.getValueLength()));
    }

    private schedule(ms: number): void {
        if (this.timer) clearTimeout(this.timer);
        this.timer = setTimeout(() => void this.parse(), ms);
    }

    private async parse(): Promise<void> {
        if (this.inflight) {
            this.rerun = true;
            return;
        }
        const pending: Monaco.editor.IModelContentChange[][] = [];
        this.inflight = pending;
        const result = await parseLatex(this.model.getValue());
        this.inflight = null;
        if (this.disposed || this.model.isDisposed()) return;
        this.structure = mapThroughEvents(result, pending, this.model.getValueLength());
        this.version++;
        this.project.setFromEditor(this.file, this.structure);
        for (const fn of this.listeners) fn();
        if (this.rerun) {
            this.rerun = false;
            this.schedule(debounceFor(this.model.getValueLength()));
        }
    }

    /** Called after every new parse; returns an unsubscribe function. */
    onStructure(fn: () => void): () => void {
        this.listeners.add(fn);
        return () => this.listeners.delete(fn);
    }

    /** Whether `offset` lies in the body of a math span of the last parse. */
    inMath(offset: number): boolean {
        return this.structure.math.some((m) => offset >= m.bodyFrom && offset <= m.bodyTo);
    }

    dispose(): void {
        this.disposed = true;
        if (this.timer) clearTimeout(this.timer);
        this.sub.dispose();
        this.listeners.clear();
        this.project.releaseEditor(this.file.id);
    }
}

const docs = new Map<Monaco.editor.ITextModel, { doc: LatexDoc; refs: number }>();

/** The LaTeX document of a model (null for models no editor attached, e.g. .bib files). */
export function docFor(model: Monaco.editor.ITextModel): LatexDoc | null {
    return docs.get(model)?.doc ?? null;
}

/** Every attached document (commands that only carry a project id look here). */
export function allDocs(): LatexDoc[] {
    return [...docs.values()].map((d) => d.doc);
}

/** Attach (or share) the document of `model`; dispose the result when the editor closes. */
export function attachDoc(model: Monaco.editor.ITextModel, ctx: EditorContext, file: EditorFile): { doc: LatexDoc; dispose(): void } {
    let entry = docs.get(model);
    if (!entry) {
        entry = { doc: new LatexDoc(model, ctx, file), refs: 0 };
        docs.set(model, entry);
    }
    entry.refs++;
    const held = entry;
    let released = false;
    return {
        doc: held.doc,
        dispose() {
            if (released) return;
            released = true;
            if (--held.refs > 0) return;
            held.doc.dispose();
            docs.delete(model);
        },
    };
}
