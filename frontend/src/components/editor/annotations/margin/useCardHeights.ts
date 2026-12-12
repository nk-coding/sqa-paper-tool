/**
 * Measured heights of the margin's cards (one ResizeObserver for all; a function ref per card).
 * A height stays known after its card leaves the DOM (the margin renders only the cards near the
 * view, lib/annotations/marginWindow.ts), so the layout does not jump when it comes back. The key
 * is the card's id plus its state (`heightKey`): an expanded card is taller than the same card
 * folded. Owner: R5.
 */
import { onBeforeUnmount, reactive } from "vue";

/** The cache key of a card's height: its id, and whether it is expanded. */
export const heightKey = (id: string, expanded: boolean) => (expanded ? `${id}#open` : id);

export function useCardHeights() {
    const heights = reactive(new Map<string, number>());
    const elements = new Map<string, Element>();
    const keys = new WeakMap<Element, string>();
    const observer = new ResizeObserver((entries) => {
        for (const e of entries) {
            const key = keys.get(e.target);
            const h = e.borderBoxSize?.[0]?.blockSize ?? (e.target as HTMLElement).offsetHeight;
            if (key && h > 0 && Math.abs((heights.get(key) ?? -1) - h) > 0.5) heights.set(key, h);
        }
    });

    /** `:ref="(el) => track(heightKey(id, expanded), el)"` on every card. */
    function track(key: string, el: unknown) {
        const prev = elements.get(key);
        if (el === prev) return;
        if (prev) observer.unobserve(prev);
        if (el instanceof Element) {
            elements.set(key, el);
            keys.set(el, key);
            observer.observe(el);
        } else {
            elements.delete(key);
        }
    }

    onBeforeUnmount(() => observer.disconnect());
    return { heights, track };
}
