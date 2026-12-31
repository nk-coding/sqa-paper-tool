/**
 * The card of a comment or suggestion in the manuscript PDF: pointing at its faint mark shows it as the
 * editor's hover does (lib/annotations/hoverCard.ts), with the citation card's timing and look. Claims
 * have none (their row in the panel says more). The card reads the item from the store, so a new reply
 * shows at once and a resolved or deleted item takes its card with it.
 */
import { computed, shallowRef } from "vue";
import type { Suggestion, Thread } from "@/lib/annotations/types";
import { usePdfHoverCard } from "./usePdfHoverCard";

export type ItemCardShown = { box: DOMRect } & ({ kind: "thread"; thread: Thread } | { kind: "suggestion"; suggestion: Suggestion });

export function useItemHover(store: { threads: readonly Thread[]; suggestions: readonly Suggestion[] }) {
    const at = shallowRef<{ id: string; box: DOMRect } | null>(null);
    const ctl = usePdfHoverCard<{ id: string; box: DOMRect }>((t) => (at.value = t));
    const card = computed<ItemCardShown | null>(() => {
        const t = at.value;
        if (!t) return null;
        const thread = store.threads.find((x) => x.id === t.id);
        if (thread) return { kind: "thread", thread, box: t.box };
        const suggestion = store.suggestions.find((x) => x.id === t.id);
        return suggestion ? { kind: "suggestion", suggestion, box: t.box } : null;
    });

    /** PdfViewer's `itemHover`. */
    function onItemHover(key: string | null, box: DOMRect | null) {
        const known = key && (store.threads.some((x) => x.id === key) || store.suggestions.some((x) => x.id === key));
        if (known && box) ctl.enter({ id: key, box });
        else ctl.leave();
    }

    return { card, onItemHover, cardEnter: () => ctl.cardEnter(), cardLeave: () => ctl.cardLeave(), dismiss: () => ctl.dismiss() };
}
