/**
 * The annotation layer as Monaco decorations (pure: only Monaco types, so tests run without a
 * browser). Owner: M3.
 *
 * - comment threads: tinted background (`annot-comment`), the focused one stronger;
 * - claims: underline in the status colour (`annot-claim annot-tone-<status>`);
 * - pending suggestions: the replaced text struck through (`annot-del`) and the replacement
 *   injected after it (`annot-ins`), both in the author's colour (`annot-tone-a<n>`), followed by
 *   accept/reject buttons for editors — a tracked change. Changes typed with track changes on show
 *   their buttons only while focused (the hover card has them too), and the own change the caret
 *   sits at draws the caret after its text (`annot-caret`; docs/develop/track-changes.md);
 * - fuzzy anchors (found again by similarity, not yet confirmed): dashed (`annot-fuzzy`);
 * - one dot per line in the line-decorations gutter, coloured by the kinds starting there;
 * - claims: one review mark per line in the glyph margin, its icon (shape) and colour by the most
 *   urgent review state of the claims starting there (`annot-vmark is-<state>`), with a hover
 *   (state, checker verdict, evidence, verify/reject links) from `hover`; the claim text gets the
 *   same hover.
 *
 * Every decoration carries `annot-ref-<id>` so clicks on injected text find their item.
 * `main[i]` names the placed annotation whose range decoration `i` is (else -1): the editor
 * reads moved ranges back from those.
 */
import type * as Monaco from "monaco-editor";
import { groupByLine, type Placed, type Range } from "@/lib/annotations/ranges";
import { mostUrgent, type MarkerState } from "@/lib/annotations/review";

export interface Position {
    lineNumber: number;
    column: number;
}

/** Offset → position of the model the decorations are for. */
export type PositionAt = (offset: number) => Position;

export interface LayerConstants {
    /** `TrackedRangeStickiness.NeverGrowsWhenTypingAtEdges`. */
    stickiness: Monaco.editor.TrackedRangeStickiness;
    /** `InjectedTextCursorStops.None`. */
    noCursorStop: Monaco.editor.InjectedTextCursorStops;
}

export interface LayerDecorations {
    decorations: Monaco.editor.IModelDeltaDecoration[];
    main: number[];
}

const BUTTONS = ["accept", "reject"] as const;
export type Decision = (typeof BUTTONS)[number];

/** A document range as a Monaco range. */
export function toMonacoRange(r: Range, positionAt: PositionAt): Monaco.IRange {
    const a = positionAt(r.from);
    const b = positionAt(Math.max(r.from, r.to));
    return { startLineNumber: a.lineNumber, startColumn: a.column, endLineNumber: b.lineNumber, endColumn: b.column };
}

export const refClass = (id: string) => `annot-ref-${id}`;

/** The item id and button a clicked element of the layer stands for. */
export function refOf(el: Element | null | undefined): { id: string; decision: Decision | null } | null {
    const classes = el ? [...el.classList] : [];
    const ref = classes.find((c) => c.startsWith("annot-ref-"));
    if (!ref) return null;
    const decision = BUTTONS.find((b) => classes.includes(`annot-${b}`)) ?? null;
    return { id: ref.slice("annot-ref-".length), decision };
}

function markClass(p: Placed, active: boolean): string {
    const base = p.kind === "thread" ? "annot-comment" : p.kind === "claim" ? `annot-claim annot-tone-${p.status ?? "unchecked"} annot-rv-${p.marker ?? "unverified"}` : `annot-del annot-tone-a${p.tone ?? 0}`;
    return `${base} ${refClass(p.id)}${active ? " annot-active" : ""}${p.fuzzy ? " annot-fuzzy" : ""}`;
}

function suggestionTail(p: Placed, at: Monaco.IRange, decide: boolean, active: boolean, k: LayerConstants): Monaco.editor.IModelDeltaDecoration[] {
    const end = { startLineNumber: at.endLineNumber, startColumn: at.endColumn, endLineNumber: at.endLineNumber, endColumn: at.endColumn };
    const inject = (content: string, cls: string): Monaco.editor.IModelDeltaDecoration => ({
        range: end,
        options: { stickiness: k.stickiness, showIfCollapsed: true, after: { content, inlineClassName: `${cls} ${refClass(p.id)}`, cursorStops: k.noCursorStop } },
    });
    const out: Monaco.editor.IModelDeltaDecoration[] = [];
    // Injected text is a single line: show line breaks of the replacement as ⏎.
    const text = (p.replacement ?? "").replace(/\r?\n/g, " ⏎ ");
    const look = `annot-ins annot-tone-a${p.tone ?? 0}${p.caret ? " annot-caret" : ""}`;
    if (text) out.push(inject(text, look));
    // No-break spaces give the icon buttons their width.
    if (decide && (!p.tracked || active)) for (const b of BUTTONS) out.push(inject("\u00a0\u00a0", `annot-btn annot-${b}`));
    return out;
}

/** A line marker's range: collapsed at the line start and never growing, so text inserted there
 *  (a pasted paragraph, a remote edit) moves the marker along instead of putting it on every line. */
const lineMark = (line: number) => ({ startLineNumber: line, startColumn: 1, endLineNumber: line, endColumn: 1 });

function gutterDots(placed: readonly Placed[], positionAt: PositionAt, k: LayerConstants): Monaco.editor.IModelDeltaDecoration[] {
    const lines = groupByLine(placed, (pos) => positionAt(pos).lineNumber);
    return [...lines].map(([line, list]) => ({
        range: lineMark(line),
        options: { stickiness: k.stickiness, linesDecorationsClassName: `annot-dot ${[...new Set(list.map((p) => `is-${p.kind}`))].sort().join(" ")}` },
    }));
}

/** Hover text of the claims with these ids (trusted markdown with command links), if any. */
export type ClaimHover = (ids: string[]) => Monaco.IMarkdownString | undefined;

function reviewMarks(placed: readonly Placed[], positionAt: PositionAt, k: LayerConstants, hover?: ClaimHover): Monaco.editor.IModelDeltaDecoration[] {
    const lines = groupByLine(placed.filter((p) => p.kind === "claim"), (pos) => positionAt(pos).lineNumber);
    return [...lines].map(([line, list]) => {
        const state: MarkerState = mostUrgent(list.map((p) => p.marker ?? "unverified"));
        const message = hover?.(list.map((p) => p.id));
        return {
            range: lineMark(line),
            options: { stickiness: k.stickiness, glyphMarginClassName: `annot-vmark is-${state} ${refClass(list[0].id)}`, ...(message ? { glyphMarginHoverMessage: message } : {}) },
        };
    });
}

/** All decorations for the placed annotations of one file. */
export function layerDecorations(
    placed: readonly Placed[], active: string | null, decide: boolean, positionAt: PositionAt, k: LayerConstants, hover?: ClaimHover,
): LayerDecorations {
    const decorations: Monaco.editor.IModelDeltaDecoration[] = [];
    const main: number[] = [];
    placed.forEach((p, i) => {
        const range = toMonacoRange(p, positionAt);
        main.push(i);
        const message = p.kind === "claim" ? hover?.([p.id]) : undefined;
        decorations.push({ range, options: { stickiness: k.stickiness, showIfCollapsed: true, inlineClassName: markClass(p, p.id === active), ...(message ? { hoverMessage: message } : {}) } });
        if (p.kind === "suggestion") for (const d of suggestionTail(p, range, decide, p.id === active, k)) (decorations.push(d), main.push(-1));
    });
    for (const d of gutterDots(placed, positionAt, k)) (decorations.push(d), main.push(-1));
    for (const d of reviewMarks(placed, positionAt, k, hover)) (decorations.push(d), main.push(-1));
    return { decorations, main };
}
