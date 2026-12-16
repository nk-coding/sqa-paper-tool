/**
 * Measured heights of the margin's cards (one ResizeObserver for all; a function ref per card).
 * A height stays known after its card leaves the DOM (the margin renders only the cards near the
 * view, lib/annotations/marginWindow.ts), so the layout does not jump when it comes back. The key
 * is the card's id plus its state (`heightKey`): an expanded card is taller than the same card
 * folded. One element changes key when its card is focused or unfocused; its sizes from then on
 * are recorded under the new key (a fresh observation reports the current size at once), never
 * under the old one. Owner: R5.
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

    function forget(key: string) {
        const el = elements.get(key);
        elements.delete(key);
        if (el && keys.get(el) === key) {
            keys.delete(el);
            observer.unobserve(el);
        }
    }

    /** `:ref="(el) => track(heightKey(id, expanded), el)"` on every card. */
    function track(key: string, el: unknown) {
        if (!(el instanceof Element)) return forget(key);
        if (elements.get(key) === el && keys.get(el) === key) return;
        const old = keys.get(el);
        if (old !== undefined && old !== key && elements.get(old) === el) elements.delete(old);
        const prev = elements.get(key);
        if (prev && prev !== el) forget(key);
        elements.set(key, el);
        keys.set(el, key);
        observer.unobserve(el);
        observer.observe(el);
    }

    onBeforeUnmount(() => observer.disconnect());
    return { heights, track };
}
