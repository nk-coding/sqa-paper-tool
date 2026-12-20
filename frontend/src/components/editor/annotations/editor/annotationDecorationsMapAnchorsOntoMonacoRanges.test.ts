import { describe, expect, it } from "vitest";
import type * as Monaco from "monaco-editor";
import { anchorRange, placementsFor, type Placed } from "@/lib/annotations/ranges";
import type { Anchor, Claim, Thread } from "@/lib/annotations/types";
import { layerDecorations, refOf, toMonacoRange, type LayerConstants, type PositionAt } from "./decorations";
import { menuKinds } from "./menu";
import { annotationCss } from "./theme";
import { rightsOf } from "@/lib/annotations/roles";

/** Offset → 1-based line/column of `text`, as `ITextModel.getPositionAt` answers. */
function positionsOf(text: string): PositionAt {
    return (offset) => {
        const before = text.slice(0, Math.max(0, Math.min(offset, text.length))).split("\n");
        return { lineNumber: before.length, column: before[before.length - 1].length + 1 };
    };
}

const DOC = "alpha beta\ngamma delta\n";
const at = positionsOf(DOC);
const K = { stickiness: 1, noCursorStop: 3 } as unknown as LayerConstants;
const anchor = (over: Partial<Anchor> = {}): Anchor => ({
    id: "a", file_id: "f1", path: "main.tex", start: 0, end: 0, quote: "q", state: "ok", confidence: 1,
    rel_start: null, rel_end: null, ...over,
});

describe("anchor → Monaco range", () => {
    it("maps the decoded sticky positions onto lines and 1-based columns", () => {
        const decode = (b64: string) => ({ S: 11, E: 16 })[b64] ?? null;
        const r = anchorRange(anchor({ start: 0, end: 5, rel_start: "S", rel_end: "E" }), decode, DOC.length)!;
        expect(toMonacoRange(r, at)).toEqual({ startLineNumber: 2, startColumn: 1, endLineNumber: 2, endColumn: 6 });
    });
    it("spans lines and never inverts", () => {
        expect(toMonacoRange({ from: 6, to: 16 }, at)).toEqual({ startLineNumber: 1, startColumn: 7, endLineNumber: 2, endColumn: 6 });
        expect(toMonacoRange({ from: 6, to: 2 }, at)).toEqual({ startLineNumber: 1, startColumn: 7, endLineNumber: 1, endColumn: 7 });
    });
    it("places a file's threads and claims at their live ranges", () => {
        const placed = placementsFor("f1", {
            threads: [{ id: "t", anchor: anchor({ start: 6, end: 10 }), resolved_at: null } as unknown as Thread],
            claims: [{ id: "c", anchor: anchor({ start: 11, end: 16, state: "fuzzy" }), status: "supported" } as unknown as Claim],
            suggestions: [],
        }, () => null, DOC.length);
        const { decorations } = layerDecorations(placed, null, false, at, K);
        expect(decorations[0].range).toMatchObject({ startLineNumber: 1, startColumn: 7, endColumn: 11 });
        expect(decorations[1].options.inlineClassName).toBe("annot-claim annot-tone-supported annot-rv-unverified annot-ref-c annot-fuzzy");
    });
    it("marks each claim line in the glyph margin by its most urgent review state, with the hover", () => {
        const claims: Placed[] = [
            { kind: "claim", id: "a", from: 0, to: 5, marker: "verified" },
            { kind: "claim", id: "b", from: 6, to: 10, marker: "rejected" },
            { kind: "claim", id: "c", from: 11, to: 16, marker: "disagrees" },
        ];
        const hover = (ids: string[]) => ({ value: ids.join("+"), isTrusted: true });
        const { decorations } = layerDecorations(claims, null, false, at, K, hover);
        const marks = decorations.filter((d) => d.options.glyphMarginClassName);
        expect(marks.map((d) => [d.range.startLineNumber, d.options.glyphMarginClassName])).toEqual([
            [1, "annot-vmark is-rejected annot-ref-a"], [2, "annot-vmark is-disagrees annot-ref-c"],
        ]);
        expect(marks[0].options.glyphMarginHoverMessage).toEqual({ value: "a+b", isTrusted: true });
        expect(decorations[0].options.hoverMessage).toEqual({ value: "a", isTrusted: true });
        expect(annotationCss()).toContain(".annot-vmark.is-rejected { --annot-vmark: var(--destructive); }");
    });
});

describe("annotation decorations", () => {
    const placed: Placed[] = [
        { kind: "thread", id: "t", from: 6, to: 10 },
        { kind: "suggestion", id: "s", from: 11, to: 16, replacement: "GAMMA" },
    ];
    const classes = (d: Monaco.editor.IModelDeltaDecoration) =>
        d.options.inlineClassName ?? d.options.after?.inlineClassName ?? d.options.linesDecorationsClassName;

    it("draws comments, struck-out suggestions, the replacement and decide buttons", () => {
        const { decorations, main } = layerDecorations(placed, null, true, at, K);
        expect(decorations.map(classes)).toEqual([
            "annot-comment annot-ref-t", "annot-del annot-tone-a0 annot-ref-s", "annot-ins annot-tone-a0 annot-ref-s",
            "annot-btn annot-accept annot-ref-s", "annot-btn annot-reject annot-ref-s",
            "annot-dot is-thread", "annot-dot is-suggestion",
        ]);
        expect(decorations[2].options.after?.content).toBe("GAMMA");
        expect(main).toEqual([0, 1, -1, -1, -1, -1, -1]);
    });
    it("leaves the buttons out for those who may not decide and marks the focused item", () => {
        const { decorations } = layerDecorations(placed, "t", false, at, K);
        expect(decorations.map(classes)).not.toContain("annot-btn annot-accept annot-ref-s");
        expect(classes(decorations[0])).toBe("annot-comment annot-ref-t annot-active");
    });
    it("reads the item and button back from a clicked element's classes", () => {
        const el = { classList: ["mtk1", "annot-btn", "annot-reject", "annot-ref-s-1"] } as unknown as Element;
        expect(refOf(el)).toEqual({ id: "s-1", decision: "reject" });
        expect(refOf({ classList: ["mtk1"] } as unknown as Element)).toBeNull();
    });
    it("colours every claim status from its app token", () => {
        expect(annotationCss()).toContain(".annot-tone-contradicted { --annot-tone: var(--destructive); }");
        expect(annotationCss()).toContain(".annot-tone-supported { --annot-tone: var(--house-in); }");
    });
});

describe("selection menu", () => {
    it("offers what the role allows, and asking the agent only to members", () => {
        expect(menuKinds({ ...rightsOf("editor"), ask: true })).toEqual(["comment", "claim", "suggest", "needsEvidence", "ask"]);
        expect(menuKinds({ ...rightsOf("commenter"), ask: true })).toEqual(["comment", "needsEvidence", "ask"]);
        expect(menuKinds({ ...rightsOf("commenter"), needsEvidence: false, ask: false })).toEqual(["comment"]);
        expect(menuKinds({ ...rightsOf("viewer"), ask: false })).toEqual([]);
    });
});
