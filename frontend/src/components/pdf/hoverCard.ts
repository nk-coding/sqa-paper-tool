/**
 * When a hover card over the PDF (a citation's paper) shows and goes (docs/develop/architecture.md,
 * "Zoom and links"): it shows once the pointer has rested on its target for `CARD_SHOW_MS` (at once
 * when another card is already up: moving along citations does not wait again), and it goes
 * `CARD_HIDE_MS` after the pointer left the target, unless the pointer reached the card by then (its
 * action stays reachable, like the editor's glyph hovers). Scrolling dismisses it at once. Pure: the
 * caller supplies the timers and shows the card.
 */
export const CARD_SHOW_MS = 300;
export const CARD_HIDE_MS = 300;

export interface HoverTarget {
    /** The same id means the same card (the pointer moving within one citation). */
    id: string;
}

export function createHoverCard<T extends HoverTarget>(host: {
    later(fn: () => void, ms: number): () => void;
    show(target: T | null): void;
}) {
    let shown: T | null = null;
    let onCard = false;
    let pending: (() => void) | null = null;
    /** The target a pending show is for (moving within it does not restart the wait). */
    let pendingId: string | null = null;
    /** A pending hide (moving on over nothing does not restart its wait either). */
    let hiding = false;
    const cancel = () => (pending?.(), (pending = null), (pendingId = null), (hiding = false));
    const set = (t: T | null) => {
        cancel();
        if (t?.id === shown?.id) return;
        shown = t;
        host.show(t);
    };

    return {
        /** The pointer is on a target. */
        enter(t: T) {
            if (t.id === shown?.id) return cancel();
            if (t.id === pendingId) return;
            cancel();
            if (shown) return set(t);
            pending = host.later(() => set(t), CARD_SHOW_MS);
            pendingId = t.id;
        },
        /** The pointer left the target (or is on nothing that has a card). */
        leave() {
            if (hiding) return;
            cancel();
            if (!shown || onCard) return;
            pending = host.later(() => !onCard && set(null), CARD_HIDE_MS);
            hiding = true;
        },
        cardEnter() {
            onCard = true;
            cancel();
        },
        cardLeave() {
            onCard = false;
            this.leave();
        },
        /** Scrolling, Escape, a click: gone now. */
        dismiss() {
            onCard = false;
            set(null);
        },
        current: () => shown,
    };
}
