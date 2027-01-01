/**
 * What the manuscript PDF shows and marks while it shows the preview with suggestions: the review items
 * at their place in the preview (lib/suggestionPreview.ts) and the marks of its changes. A deletion has
 * no text of its own, so a thin bar stands where it was. A change with neither an exact position nor
 * words to look for (only markup, a label) gets no mark: the line under the PDF's bar lists it instead.
 */
import { computed, type Ref } from "vue";
import type { ItemMark } from "@/components/pdf/mark";
import type { MarginEntry } from "@/lib/annotations/marginEntries";
import type { BuildPositions } from "@/lib/positions/load";
import { deletionBar, inPreview, type SuggestionPreview } from "@/lib/suggestionPreview";
import type { MarkSource } from "./reviewMark";

export const DELETION_COLOR = "var(--destructive)";

/** The marks of the preview: words of a change as `found`, a bar for each deletion with a known place. */
export function previewMarks(p: SuggestionPreview, found: readonly ItemMark[], positions: BuildPositions | null): ItemMark[] {
    const deleted = new Map(p.changes.filter((c) => c.new_start === c.new_end).map((c) => [c.id, c]));
    const out: ItemMark[] = [];
    for (const m of found) if (!deleted.has(m.key) && (m.exact || m.segments.some(Boolean))) out.push(m);
    for (const c of deleted.values()) {
        const at = positions?.status === "ready" ? positions.items[c.anchor_id] : null;
        if (at) out.push({ key: c.id, pages: deletionBar(at.start), segments: [], tone: "suggestion", exact: true, color: DELETION_COLOR, look: "coverage" });
    }
    return out;
}

export function usePreviewView(shown: Ref<SuggestionPreview | null>, store: MarkSource, marking: () => boolean) {
    const at = <T extends { anchor: MarginEntry["item"]["anchor"] }>(list: readonly T[]): T[] => {
        const p = shown.value;
        return p ? list.map((i) => inPreview(p, i)) : (list as T[]);
    };
    const threads = computed(() => at(store.threads));
    const claims = computed(() => at(store.claims));
    const suggestions = computed(() => at(store.suggestions));
    /** The annotations store as the preview sees it: every item at its preview place, no live ranges or drafts. */
    const items: MarkSource = {
        get focus() {
            // A deletion has no words to ring: its bar is its mark.
            const f = store.focus;
            return f && shown.value?.changes.some((c) => c.id === f.id && c.new_start === c.new_end) ? null : f;
        },
        get threads() { return threads.value; },
        get claims() { return claims.value; },
        get suggestions() { return suggestions.value; },
        get draft() { return shown.value ? null : store.draft; },
        liveRange: (id) => (shown.value ? null : store.liveRange(id)),
    };
    return {
        shown,
        items,
        /** The listed entries at their preview place (null: no preview is shown). */
        placed: (listed: readonly MarginEntry[]): readonly MarginEntry[] | null => {
            const p = shown.value;
            return p ? listed.map((e) => ({ ...e, item: inPreview(p, e.item) }) as MarginEntry) : null;
        },
        marks: (found: readonly ItemMark[], positions: BuildPositions | null): readonly ItemMark[] | null => {
            if (!shown.value) return null;
            return marking() ? previewMarks(shown.value, found, positions) : [];
        },
    };
}

export type PreviewView = ReturnType<typeof usePreviewView>;
