/**
 * Verify's PDF with "Mark all claims" on (ADR 9): every item the queue lists marked in the manuscript, a
 * claim in its marker state's colour (as its pill in the queue), a needs-evidence mark amber with
 * a dashed underline; text without a claim stays plain, so gaps show by eye. Placed like the
 * editor's PDF rail (ADR 5): exact from the build's positions, else SyncTeX and the file's text
 * (usePdfPlaces.ts). Loads nothing until the view is shown (`enabled`).
 */
import { computed, type Ref } from "vue";
import type { ItemMark } from "@/components/pdf/mark";
import type { EditorSession } from "@/components/editor/shell/session";
import { useProjectTexts } from "@/components/editor/pdf/useManuscriptPdf";
import { projectMacroTexts } from "@/components/editor/pdf/projectMacroTexts";
import { useItemMarks, usePdfSources } from "@/components/editor/pdf/usePdfPlaces";
import { MARKER_STATES, markerLook, markerState, type MarkerState } from "@/lib/annotations/review";
import type { VerifyItem } from "@/lib/annotations/types";

/** A needs-evidence mark's colour: its queue badge's. */
export const STATEMENT_COLOR = "var(--accent-amber)";

/** The colour and look of each placed item's mark (`raw`: the marks by item id, in any order). */
export function coverageMarks(raw: readonly ItemMark[], items: readonly VerifyItem[]): ItemMark[] {
    const byId = new Map(items.map((i) => [i.id, i]));
    return raw.flatMap((m): ItemMark[] => {
        const item = byId.get(m.key);
        if (!item) return [];
        if (item.type === "statement") return [{ ...m, color: STATEMENT_COLOR, look: "statement" as const }];
        return [{ ...m, color: markerLook(markerState(item)).cssVar, look: "coverage" as const }];
    });
}

/** The legend: listed claims per marker state (only states that occur, in the pills' order), the
 *  listed statements, and how many listed items have no place in this PDF. */
export interface CoverageCounts {
    states: { state: MarkerState; n: number }[];
    statements: number;
    notInPdf: number;
}

export function coverageCounts(items: readonly VerifyItem[], marked: ReadonlySet<string>): CoverageCounts {
    const per = new Map<MarkerState, number>();
    let statements = 0;
    for (const i of items) {
        if (i.type === "statement") statements++;
        else per.set(markerState(i), (per.get(markerState(i)) ?? 0) + 1);
    }
    const states = MARKER_STATES.filter((s) => per.has(s)).map((state) => ({ state, n: per.get(state)! }));
    return { states, statements, notInPdf: items.filter((i) => !marked.has(i.id)).length };
}

export function useDocumentMarks(opts: {
    session: Readonly<Ref<EditorSession | null>>;
    synctexUrl: Readonly<Ref<string | null>>;
    positionsUrl: Readonly<Ref<string | null>>;
    listed: () => readonly VerifyItem[];
    enabled: () => boolean;
}) {
    const texts = useProjectTexts(() => opts.session.value);
    const sources = usePdfSources({ positionsUrl: opts.positionsUrl, synctexUrl: opts.synctexUrl, enabled: opts.enabled });
    const raw = useItemMarks({
        sources, textOf: texts.textOf, textsArrived: texts.arrived, enabled: opts.enabled,
        listed: () => opts.listed().map((i) => ({ key: i.id, kind: "claim" as const, item: i })),
        // The queue's anchors are resolved against the file's current text, which textOf reads.
        liveRange: () => null,
        macros: () => projectMacroTexts(opts.session.value),
    });
    const marks = computed(() => coverageMarks(raw.value, opts.listed()));
    const counts = computed(() => coverageCounts(opts.listed(), new Set(marks.value.map((m) => m.key))));
    return { marks, counts };
}
