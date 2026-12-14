import { describe, expect, it } from "vitest";
import type * as Monaco from "monaco-editor";
import { placementsFor } from "@/lib/annotations/ranges";
import type { Anchor, Suggestion } from "@/lib/annotations/types";
import { layerDecorations, type LayerConstants, type PositionAt } from "./decorations";
import { annotationCss } from "./theme";

const at: PositionAt = (o) => ({ lineNumber: 1, column: o + 1 });
const K = { stickiness: 1, noCursorStop: 3 } as unknown as LayerConstants;
const anchor: Anchor = { id: "", file_id: "f", path: "main.tex", start: 4, end: 9, quote: "quick", state: "ok", confidence: 1, rel_start: null, rel_end: null };
const sug = (over: Partial<Suggestion>): Suggestion => ({
    id: "s", anchor, replacement: "slow", rationale: null, author_kind: "user", chat_id: null, created_by: "u1",
    status: "pending", created_at: "2026-12-14T10:00:00Z", ...over,
});
const classes = (ds: Monaco.editor.IModelDeltaDecoration[]) => ds.map((d) => d.options.inlineClassName ?? d.options.after?.inlineClassName).filter(Boolean);

describe("tracked changes in the editor", () => {
    it("are drawn in their author's colour, with the own caret after the inserted text", () => {
        const placed = placementsFor("f", { threads: [], claims: [], suggestions: [sug({ tracked: true, caret: true })] }, () => null, 20);
        const tone = placed[0].tone!;
        expect(tone).toBeGreaterThan(0);
        const { decorations } = layerDecorations(placed, null, true, at, K);
        expect(classes(decorations)).toEqual([`annot-del annot-tone-a${tone} annot-ref-s`, `annot-ins annot-tone-a${tone} annot-caret annot-ref-s`]);
        expect(annotationCss()).toContain(`.annot-tone-a${tone}`);
    });

    it("show their accept and reject buttons only while focused", () => {
        const placed = placementsFor("f", { threads: [], claims: [], suggestions: [sug({ tracked: true })] }, () => null, 20);
        expect(classes(layerDecorations(placed, null, true, at, K).decorations).some((c) => c!.includes("annot-btn"))).toBe(false);
        expect(classes(layerDecorations(placed, "s", true, at, K).decorations).filter((c) => c!.includes("annot-btn"))).toHaveLength(2);
    });
});
