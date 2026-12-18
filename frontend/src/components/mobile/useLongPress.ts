/**
 * A press held still for {@link LONG_PRESS_MS} (ADR 7 §2): the tap equivalent of a hover. The mobile
 * shell shows a control's name on it (tooltips, `TouchHint.vue`) and opens a row's "…" menu with it
 * (never the only way there). The click that ends a long press is swallowed, so the control does not
 * also act; the browser's own long-press menu is kept away while it is armed.
 */
import { onBeforeUnmount, type Ref } from "vue";
import { useEventListener } from "@vueuse/core";

export const LONG_PRESS_MS = 500;
/** A finger that moves further than this (px) is scrolling, not pressing. */
export const LONG_PRESS_SLOP = 10;

export function useLongPress(target: Ref<HTMLElement | null | undefined>, onLongPress: (e: PointerEvent) => void): void {
    let timer: ReturnType<typeof setTimeout> | null = null;
    let origin: { x: number; y: number } | null = null;
    let fired = false;

    const cancel = () => {
        if (timer) clearTimeout(timer);
        timer = null;
        origin = null;
    };

    useEventListener(target, "pointerdown", (e: PointerEvent) => {
        if (e.pointerType === "mouse") return;
        cancel();
        fired = false;
        origin = { x: e.clientX, y: e.clientY };
        timer = setTimeout(() => {
            timer = null;
            fired = true;
            onLongPress(e);
        }, LONG_PRESS_MS);
    });
    useEventListener(target, "pointermove", (e: PointerEvent) => {
        if (origin && Math.hypot(e.clientX - origin.x, e.clientY - origin.y) > LONG_PRESS_SLOP) cancel();
    });
    for (const ev of ["pointerup", "pointercancel", "pointerleave"] as const) useEventListener(target, ev, cancel);
    useEventListener(target, "contextmenu", (e: Event) => (timer || fired) && e.preventDefault());
    useEventListener(target, "click", (e: Event) => {
        if (!fired) return;
        fired = false;
        e.preventDefault();
        e.stopImmediatePropagation();
    }, { capture: true });
    onBeforeUnmount(cancel);
}
