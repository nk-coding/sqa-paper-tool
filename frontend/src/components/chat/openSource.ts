/**
 * Opening a cited source in the reader column. Owner: chat.
 * The reader shows one paper at a time; the pdf store's focus (keyed by the
 * paper id) makes its viewer jump to the page and paint the item's rects, or
 * — without rects — the loosely matched quote.
 */
import type { ChatSource } from "@/lib/chatTypes";
import { usePdfStore } from "@/stores/pdf";

export function sourcePage(src: Pick<ChatSource, "page" | "locator">): number {
    return src.locator?.page ?? src.page ?? 1;
}

/** Point the reader at `src`; returns the paper id the reader must show (null: not openable). */
export function focusSource(src: ChatSource): string | null {
    if (!src.paper_id) return null;
    usePdfStore().openAt(src.paper_id, sourcePage(src), {
        rects: src.locator?.rects,
        quote: src.quote || undefined,
        matches: src.matches,
    });
    return src.paper_id;
}

/** "arxiv:2401.01234 · Figure 3 · p. 5" style line parts. */
export function sourceParts(src: ChatSource): { ref: string; label: string; page: number | null } {
    return { ref: src.ref ?? src.paper_id ?? "?", label: src.label || src.key || "", page: src.locator?.page ?? src.page };
}
