/**
 * What a paper item dropped into a .tex file does (the drop itself: `evidenceDrop.ts`):
 *
 * 1. the paper gets its citation key (`POST …/bib/add`; a key of the user's own .bib wins);
 * 2. one edit through the editor — so it reaches Yjs like typing and one undo takes it back —
 *    inserts `\cite{key}` (or appends the key to a `\cite` right before the drop), or with Alt the
 *    item's text as a quotation followed by the cite (`citeDrop.ts`);
 * 3. the item becomes evidence: of the claim that already covered the drop place, else of a new
 *    citation claim on the sentence around the cite, created once the server has the edit.
 *
 * The server's `cite_item` agent tool does the same in one call (`writing/citing.py`).
 *
 * A dropped source span (ADR 2: `src:` address) inserts nothing (sources have no `\cite`): it becomes
 * evidence of the claim that covers the drop place, else of a new claim on the sentence there
 * ({@link linkSourceDropped}).
 */
import type * as Monaco from "monaco-editor";
import type * as Y from "yjs";

import type { EditorContext, EditorFile } from "@/components/editor/context";
import { relRange } from "@/components/editor/annotations/editor/rel";
import { createAnnotationsApi, type AnnotationsApi } from "@/lib/annotations/api";
import { useAnnotationsStore } from "@/lib/annotations/store";
import type { EvidenceDrag } from "@/lib/evidenceDrag";

import { citeEdit, loadsCsquotes, quoteEdit, type CiteDropEdit } from "./citeDrop";
import { isTexPath, latexProject } from "./project";

export interface CiteHost {
    editor: Monaco.editor.IStandaloneCodeEditor;
    model: Monaco.editor.ITextModel;
    ctx: EditorContext;
    file: EditorFile;
    ytext: Y.Text;
}

export type CiteOutcome = { key: string; claim: "created" | "added" | "none"; quoted: boolean };

const SYNC_TRIES = 20; // ~15 s: the server applies the edit when the Yjs update arrives
const SYNC_DELAY_MS = 250;
const NEVER_GROWS = 1; // Monaco TrackedRangeStickiness.NeverGrowsWhenTypingAtEdges

const sleep = (ms: number) => new Promise((r) => setTimeout(r, ms));
const point = (p: Monaco.IPosition): Monaco.IRange =>
    ({ startLineNumber: p.lineNumber, startColumn: p.column, endLineNumber: p.lineNumber, endColumn: p.column });

/** The item a PDF selection belongs to: the best search hit of the paper on its page. */
export async function resolveItem(api: AnnotationsApi, d: EvidenceDrag): Promise<{ key: string; text: string } | null> {
    if (d.itemKey) return { key: d.itemKey, text: d.text };
    const hits = await api.papers.search(d.paperId, d.text.slice(0, 300)).catch(() => []);
    const hit = hits.find((h) => !d.page || h.locator?.page === d.page) ?? hits[0];
    return hit ? { key: hit.key, text: d.text } : null;
}

/** Any .tex file of the project loads csquotes (the preamble may live in another file). */
async function projectLoadsCsquotes(h: CiteHost): Promise<boolean> {
    if (loadsCsquotes(h.model.getValue())) return true;
    const project = latexProject(h.ctx);
    const others = h.ctx.files.value.filter((f) => f.kind === "text" && isTexPath(f.path) && f.id !== h.file.id);
    const texts = await Promise.all(others.map((f) => project.readText(f)));
    return texts.some((t) => !!t && loadsCsquotes(t));
}

/** A placed claim of this file whose passage (where the editor draws it now) contains `from..to`. */
function coveringClaim(h: CiteHost, from: number, to: number): string | null {
    const store = useAnnotationsStore();
    for (const c of store.claims) {
        if (c.anchor.file_id !== h.file.id || c.anchor.state === "orphaned") continue;
        const r = store.liveRange(c.id) ?? { from: c.anchor.start, to: c.anchor.end };
        if (r.from <= from && to <= r.to) return c.id;
    }
    return null;
}

/** Apply the edit as one undo step; the inserted passage is tracked by the returned decorations. */
function applyEdit(h: CiteHost, edit: CiteDropEdit): Monaco.editor.IEditorDecorationsCollection {
    const at = h.model.getPositionAt(edit.from);
    if (edit.insert) h.editor.executeEdits("sqa.evidenceDrop", [{ range: point(at), text: edit.insert, forceMoveMarkers: true }]);
    const span = { from: Math.min(edit.spanStart, edit.citeStart), to: edit.citeEnd };
    const s = h.model.getPositionAt(span.from);
    const e = h.model.getPositionAt(span.to);
    const caret = h.model.getPositionAt(edit.citeEnd);
    h.editor.setPosition(caret);
    h.editor.revealPositionInCenterIfOutsideViewport(caret);
    h.editor.focus();
    return h.editor.createDecorationsCollection([{
        range: { startLineNumber: s.lineNumber, startColumn: s.column, endLineNumber: e.lineNumber, endColumn: e.column },
        options: { stickiness: NEVER_GROWS },
    }]);
}

/** The sentence around the tracked span once the server's text agrees with ours there (or null). */
async function syncedSentence(h: CiteHost, api: AnnotationsApi, span: Monaco.editor.IEditorDecorationsCollection) {
    for (let i = 0; i < SYNC_TRIES; i++) {
        const r = span.getRange(0);
        if (!r || h.model.isDisposed()) return null;
        const from = h.model.getOffsetAt(r.getStartPosition());
        const to = h.model.getOffsetAt(r.getEndPosition());
        const ctx = await api.claims.context(h.file.id, from, to).catch(() => null);
        const ours = ctx && h.model.getValue().slice(ctx.sentence_start, ctx.sentence_end);
        if (ctx && ours === ctx.sentence && ctx.sentence_end >= to && ctx.sentence_start <= from) {
            return { start: ctx.sentence_start, end: ctx.sentence_end };
        }
        await sleep(SYNC_DELAY_MS * (i < 4 ? 1 : i < 10 ? 2 : 4));
    }
    return null;
}

async function linkClaim(h: CiteHost, api: AnnotationsApi, existing: string | null,
    span: Monaco.editor.IEditorDecorationsCollection, evidence: { paper: string; item_key: string }): Promise<CiteOutcome["claim"]> {
    const store = useAnnotationsStore();
    if (existing) {
        await api.claims.addEvidence(existing, evidence.paper, evidence.item_key);
        store.focusItem("claim", existing, false);
        return "added";
    }
    const sentence = await syncedSentence(h, api, span);
    if (!sentence) return "none";
    const claim = await api.claims.create(relRange(h.ytext, h.file.id, sentence.start, sentence.end), "citation", undefined, [evidence]);
    await store.reload("claims");
    store.focusItem("claim", claim.id, false);
    return "created";
}

/** A dropped source span at `offset`: evidence of the covering claim, else of a new claim on the sentence. */
export async function linkSourceDropped(h: CiteHost, address: string, offset: number): Promise<CiteOutcome["claim"]> {
    const api = createAnnotationsApi(h.ctx);
    const store = useAnnotationsStore();
    const existing = coveringClaim(h, offset, offset);
    if (existing) {
        await api.claims.addEvidence(existing, address);
        await store.reload("claims");
        store.focusItem("claim", existing, false);
        return "added";
    }
    const ctx = await api.claims.context(h.file.id, offset, offset);
    const ours = h.model.getValue().slice(ctx.sentence_start, ctx.sentence_end);
    if (!ctx.sentence.trim() || ours !== ctx.sentence) return "none";
    const range = relRange(h.ytext, h.file.id, ctx.sentence_start, ctx.sentence_end);
    const claim = await api.claims.create(range, ctx.kind, ctx.cite_keys, [{ paper: address }]);
    await store.reload("claims");
    store.focusItem("claim", claim.id, false);
    return "created";
}

/** Cite the dropped item at the tracked drop place `marker` (quote: Alt was held). */
export async function citeDropped(h: CiteHost, d: EvidenceDrag, marker: Monaco.editor.IEditorDecorationsCollection,
    quote: boolean): Promise<CiteOutcome> {
    const api = createAnnotationsApi(h.ctx);
    const [{ key }, item, csquotes] = await Promise.all([
        api.refs.add({ paper_id: d.paperId }), resolveItem(api, d), quote ? projectLoadsCsquotes(h) : false,
    ]);
    const range = marker.getRange(0);
    if (!range || h.model.isDisposed()) throw new Error("the drop place is gone");
    const text = h.model.getValue();
    const offset = h.model.getOffsetAt(range.getStartPosition());
    const edit = quote ? quoteEdit(text, offset, key, item?.text || d.text, csquotes) : citeEdit(text, offset, key);
    const existing = coveringClaim(h, Math.min(edit.citeStart, edit.from), edit.from);
    const span = applyEdit(h, edit);
    try {
        const claim = item ? await linkClaim(h, api, existing, span, { paper: d.paperId, item_key: item.key }) : "none";
        return { key, claim, quoted: quote };
    } finally {
        span.clear();
    }
}
