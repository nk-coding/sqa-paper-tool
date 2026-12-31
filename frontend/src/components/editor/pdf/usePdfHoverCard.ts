/**
 * The timing of a hover card over the manuscript PDF (pdf/hoverCard.ts) on the page's own timers:
 * scrolling moves the target away from its card and Escape closes it. Citations (citeHover.ts) and
 * comments (itemHover.ts) share it, so both cards come and go alike.
 */
import { onScopeDispose } from "vue";
import { useEventListener } from "@vueuse/core";
import { createHoverCard, type HoverTarget } from "@/components/pdf/hoverCard";

export function usePdfHoverCard<T extends HoverTarget>(show: (target: T | null) => void) {
    const ctl = createHoverCard<T>({
        later: (fn, ms) => {
            const timer = window.setTimeout(fn, ms);
            return () => window.clearTimeout(timer);
        },
        show,
    });
    useEventListener(document, "scroll", () => ctl.current() && ctl.dismiss(), { capture: true, passive: true });
    useEventListener(document, "keydown", (e: KeyboardEvent) => e.key === "Escape" && ctl.current() && ctl.dismiss());
    onScopeDispose(() => ctl.dismiss());
    return ctl;
}
