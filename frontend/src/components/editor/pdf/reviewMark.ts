/**
 * The selected review-margin item (comment thread, claim, suggestion) marked in the compiled PDF.
 * Exact first: the build's positions (lib/positions, the server's position build) give where the
 * item — by its anchor id — or the source line starts and ends, and SyncTeX only where the typeset
 * lines in between begin and end (`exact` marks, painted as they are). Without positions (pending,
 * unavailable, an item newer than the build): its anchored source range → source lines → SyncTeX
 * boxes on every page the passage reaches, and the words found in the text layer.
 * Selecting another item scrolls the PDF there (once, see PdfViewer); deselecting clears the mark.
 * A draft being written (a new comment, claim or suggestion, from the editor or a PDF selection) is
 * marked the same way while no item is selected.
 * Nothing happens in the Source-only layout (the PDF is not shown, and selecting a comment must
 * not open it); a missing or stale SyncTeX simply gives no mark, without a notice.
 */
import { ref, shallowRef, toRaw, watch, type Ref, type WatchSource } from "vue";
import type { ItemMark, MarkTone, PdfMark } from "@/components/pdf/mark";
import { passageSegments } from "@/components/pdf/passageMatch";
import type { AnnotKind } from "@/lib/annotations/ranges";
import type { DraftKind } from "@/lib/annotations/store";
import type { Anchor } from "@/lib/annotations/types";
import { exactPages } from "@/lib/positions/exact";
import { loadPositions, positionIndex, positionsEpoch, type BuildPositions, type PdfPos } from "@/lib/positions/load";
import { forwardSearchRange, lineSpan, loadSyncTex, type PdfSyncObject } from "@/lib/synctex";
import type { EditorLayout } from "@/lib/writing/prefs";
import { expandMacros, type MacroTexts } from "./selectionSource";

/** What the mark needs from the annotations store (pinia store or a test double). */
export interface MarkSource {
    focus: { kind: AnnotKind; id: string; nonce: number } | null;
    threads: { id: string; anchor: Anchor }[];
    claims: { id: string; anchor: Anchor }[];
    suggestions: { id: string; anchor: Anchor }[];
    liveRange(id: string): { from: number; to: number } | null;
    /** The draft being written, if any (marked while nothing is focused). */
    draft?: { kind: DraftKind; range: { file_id: string; start: number; end: number }; path: string } | null;
}

export interface MarkTarget {
    path: string;
    /** 1-based source lines of the passage. */
    from: number;
    to: number;
    /** The passage's LaTeX source. */
    text: string;
    tone: MarkTone;
    nonce: number;
    /** The anchored item's anchor id (its positions are recorded by id). */
    anchorId?: string;
    /** Where the passage's text starts and ends: 1-based line, 0-based UTF-16 column. */
    span?: { start: SourcePoint; end: SourcePoint };
    /** The whole source line `from` (the line sent to the PDF). */
    wholeLine?: boolean;
}

export interface SourcePoint {
    line: number;
    col: number;
}

/** Line and column of `offset` in `text`. */
function pointAt(text: string, offset: number): SourcePoint {
    const before = offset > 0 ? text.lastIndexOf("\n", offset - 1) : -1;
    let line = 1;
    for (let i = text.indexOf("\n"); i >= 0 && i < offset; i = text.indexOf("\n", i + 1)) line++;
    return { line, col: offset - before - 1 };
}

/** The passage `from`..`to` of `text` without its surrounding whitespace, as source points. */
export function spanOf(text: string, from: number, to: number): { start: SourcePoint; end: SourcePoint } {
    let a = Math.max(0, Math.min(from, text.length));
    let b = Math.max(a, Math.min(to, text.length));
    while (a < b && /\s/.test(text[a])) a++;
    while (b > a && /\s/.test(text[b - 1])) b--;
    return { start: pointAt(text, a), end: pointAt(text, b) };
}

const LISTS = { thread: "threads", claim: "claims", suggestion: "suggestions" } as const;

/**
 * The source lines of the focused item: its live range in the open editor (else the anchor's saved
 * offsets) in `textOf(file)`; null without focus, for an orphaned anchor or a file that is not open.
 */
export function markTarget(src: MarkSource, textOf: (fileId: string) => string | null): MarkTarget | null {
    const f = src.focus;
    if (!f) return src.draft ? draftTarget(src.draft, textOf) : null;
    const item = focusedItem(src);
    return item ? itemTarget(item.anchor, src.liveRange(f.id), f.kind, f.nonce, textOf) : null;
}

/** The focused item in the store's lists, or undefined (none, or its list has not loaded yet). */
function focusedItem(src: MarkSource) {
    const f = src.focus;
    return f ? src[LISTS[f.kind]].find((i) => i.id === f.id) : undefined;
}

/**
 * The source lines of an item's `anchor` (its passage `range` in the open editor, else the anchor's
 * saved offsets) in `textOf(file)`; null for an orphaned anchor or a file whose text is not known.
 */
export function itemTarget(
    anchor: Anchor, range: { from: number; to: number } | null, tone: MarkTone, nonce: number, textOf: (fileId: string) => string | null,
): MarkTarget | null {
    if (anchor.state === "orphaned" || !anchor.file_id || !anchor.path) return null;
    const text = textOf(anchor.file_id);
    if (text === null) return null;
    const r = range ?? { from: anchor.start, to: anchor.end };
    return {
        path: anchor.path, ...lineSpan(text, r.from, r.to), text: text.slice(r.from, r.to), tone, nonce,
        anchorId: anchor.id, span: spanOf(text, r.from, r.to),
    };
}

/** `t` with the project's macros spelled out, so the words they print are found in the PDF. */
function spelledOut(t: MarkTarget | null, macros?: MacroTexts): MarkTarget | null {
    return t && macros?.size ? { ...t, text: expandMacros(t.text, macros) } : t;
}

const DRAFT_TONE: Record<DraftKind, MarkTone> = { comment: "thread", claim: "claim", suggest: "suggestion", needsEvidence: "thread" };
/** One nonce per draft (negative, never a focus nonce): a draft scrolls the PDF once. */
const draftNonces = new WeakMap<object, number>();
let lastDraftNonce = -1_000_000_000;

/** The passage of the draft being written, as a mark target (its offsets in the open file's text). */
export function draftTarget(draft: NonNullable<MarkSource["draft"]>, textOf: (fileId: string) => string | null): MarkTarget | null {
    const text = textOf(draft.range.file_id);
    if (text === null || draft.range.end <= draft.range.start) return null;
    const key = toRaw(draft);
    let nonce = draftNonces.get(key);
    if (nonce === undefined) draftNonces.set(key, (nonce = --lastDraftNonce));
    const { start, end } = draft.range;
    return {
        path: draft.path, ...lineSpan(text, start, end), text: text.slice(start, end), tone: DRAFT_TONE[draft.kind], nonce,
        span: spanOf(text, start, end),
    };
}

/**
 * The editor line sent to the PDF (forward search): marked along its words like a margin item, so the
 * mark sits on the line's text instead of SyncTeX's rough box. `text` is the file's source.
 */
export function cursorLineTarget(path: string, text: string, line: number, nonce: number): MarkTarget | null {
    const lines = text.split("\n");
    const source = lines[line - 1];
    if (source === undefined || !source.trim()) return null;
    return { path, from: line, to: line, text: source, tone: "cursor", nonce, wholeLine: true };
}

/** Where the target starts and ends per the build's positions: its item, its line's text, or its exact span. */
export function passageEnds(positions: BuildPositions, t: MarkTarget): { start: PdfPos; end: PdfPos } | null {
    if (positions.status !== "ready") return null;
    const idx = positionIndex(positions);
    const item = t.anchorId ? idx.item(t.anchorId) : null;
    if (item) return item;
    if (t.wholeLine) {
        const start = idx.lineEdge(t.path, t.from, "start");
        const end = idx.lineEdge(t.path, t.from, "end");
        return start && end ? { start, end } : null;
    }
    if (!t.span) return null;
    const start = idx.at(t.path, t.span.start.line, t.span.start.col, "start");
    const end = idx.at(t.path, t.span.end.line, t.span.end.col, "end");
    return start && end ? { start, end } : null;
}

/** The exact mark of a target from the build's positions, or null (then the word match applies). */
export function exactMarkOf(sync: PdfSyncObject, t: MarkTarget, positions: BuildPositions | null): PdfMark | null {
    const ends = positions ? passageEnds(positions, t) : null;
    const pages = ends && exactPages(sync, t.path, t.from, t.to, ends.start, ends.end);
    return pages ? { pages, segments: [], tone: t.tone, nonce: t.nonce, exact: true } : null;
}

/**
 * The mark of a target: exact from the build's positions when they cover it, else from the SyncTeX
 * boxes of its lines and its words in the text layer; null if the document has no boxes for it.
 */
export function markOf(sync: PdfSyncObject, t: MarkTarget, positions: BuildPositions | null = null): PdfMark | null {
    const exact = exactMarkOf(sync, t, positions);
    if (exact) return exact;
    const pages = forwardSearchRange(sync, t.path, t.from, t.to);
    return pages.length ? { pages, segments: passageSegments(t.text), tone: t.tone, nonce: t.nonce } : null;
}

/**
 * The faint mark of a listed item (the rail beside the PDF, ADR 5 §6.1), drawn like the focused one:
 * exact from the build's positions, else its words in the SyncTeX boxes; null without SyncTeX, the
 * file's text, or boxes for it.
 */
export function itemMarkOf(
    item: { id: string; kind: AnnotKind; anchor: Anchor }, range: { from: number; to: number } | null,
    src: { sync: PdfSyncObject | null; positions: BuildPositions | null; textOf: (fileId: string) => string | null; macros?: MacroTexts },
): ItemMark | null {
    const t = src.sync && spelledOut(itemTarget(item.anchor, range, item.kind, 0, src.textOf), src.macros);
    const m = t && markOf(src.sync!, t, src.positions);
    return m ? { key: item.id, pages: m.pages, segments: m.segments, tone: m.tone, exact: m.exact } : null;
}

/** Where a followed mark stands: nothing asked, SyncTeX on its way, shown, or no boxes for it. */
export type MarkState = "idle" | "loading" | "ok" | "none";

/** Where a mark finds the build's positions (null: none), and how it loads them. */
export interface PositionsSource {
    url: () => string | null;
    load?: (url: string) => Promise<BuildPositions | null>;
}

/**
 * A mark that follows `sources`: on every change, the `target` (null: no mark) is looked up in the
 * SyncTeX at `url()` (null: none) and the build's positions (`positions`, optional; a finished
 * position build recomputes the mark). Answers that arrive after a newer change are dropped; a SyncTeX
 * that fails to load gives no mark, positions that fail to load the word-matched one, quietly.
 */
export function followMark(
    sources: WatchSource[],
    target: () => MarkTarget | null,
    url: () => string | null,
    load: (url: string) => Promise<PdfSyncObject> = loadSyncTex,
    positions?: PositionsSource,
): { mark: Ref<PdfMark | null>; state: Ref<MarkState> } {
    const mark = shallowRef<PdfMark | null>(null);
    const state = ref<MarkState>("idle");
    let run = 0;
    const settle = (mine: number, next: PdfMark | null) => {
        if (mine !== run) return;
        mark.value = next;
        state.value = next ? "ok" : "none";
    };
    const positionsAt = () => positions?.url() ?? null;
    const loadPos = (at: string | null) => (at ? (positions?.load ?? loadPositions)(at).catch(() => null) : Promise.resolve(null));
    watch([...sources, positionsAt, positionsEpoch], async () => {
        const mine = ++run;
        const t = target();
        if (!t) {
            mark.value = null;
            state.value = "idle";
            return;
        }
        const at = url();
        if (!at) return settle(mine, null);
        if (mark.value?.nonce !== t.nonce) state.value = "loading";
        try {
            const [sync, pos] = await Promise.all([load(at), loadPos(positionsAt())]);
            settle(mine, markOf(sync, t, pos));
        } catch {
            settle(mine, null);
        }
    }, { immediate: true });
    return { mark, state };
}

/**
 * The mark to show in the editor's PDF pane: follows the focused item, the layout and the shown
 * build's SyncTeX. A new build recomputes the boxes under the same nonce, so it does not scroll the
 * PDF again.
 */
export function useReviewMark(opts: {
    source: MarkSource;
    layout: Ref<EditorLayout>;
    synctexUrl: Ref<string | null>;
    positionsUrl?: Ref<string | null>;
    textOf: (fileId: string) => string | null;
    /** Changes when `textOf` may answer for more files (a fetched text arrived). */
    texts?: WatchSource;
    /** What the project's macros print. */
    macros?: () => MacroTexts;
}): Ref<PdfMark | null> {
    return followMark(
        // The focused item arriving counts too: a focus set from another view before the lists (re)loaded.
        [() => opts.source.focus, () => !!focusedItem(opts.source), () => opts.source.draft, opts.layout, opts.synctexUrl, ...(opts.texts ? [opts.texts] : [])],
        () => (opts.layout.value === "source" ? null : spelledOut(markTarget(opts.source, opts.textOf), opts.macros?.())),
        () => opts.synctexUrl.value,
        loadSyncTex,
        { url: () => opts.positionsUrl?.value ?? null },
    ).mark;
}
