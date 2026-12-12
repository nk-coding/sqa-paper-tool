/**
 * Windowing for a long list of rows of one fixed height (the Verify queue): only the rows in view,
 * plus `overscan` rows each side, are rendered; the list's padding stands in for the others, so the
 * scroll height and the scrollbar are those of the whole list (docs/develop/claim-verification.md,
 * "Large queues"). The row height is measured from a rendered row once there is one.
 */
import { computed, ref, watch, type Ref } from "vue";
import { useEventListener, useResizeObserver } from "@vueuse/core";

/** Viewport height assumed before the list has one (hidden, or not laid out yet). */
const FALLBACK_VIEW = 600;

/** The rows to render (`from` inclusive, `to` exclusive) and the space above and below them. */
export function rowWindow(count: number, rowHeight: number, scrollTop: number, viewHeight: number, overscan: number) {
    const view = viewHeight > 0 ? viewHeight : FALLBACK_VIEW;
    const from = Math.max(0, Math.floor(scrollTop / rowHeight) - overscan);
    const to = Math.min(count, Math.ceil((scrollTop + view) / rowHeight) + overscan);
    return { from, to: Math.max(from, to), before: from * rowHeight, after: Math.max(0, count - Math.max(from, to)) * rowHeight };
}

/** Where to scroll so row `index` is fully visible (null: it is). */
export function scrollForRow(index: number, rowHeight: number, scrollTop: number, viewHeight: number): number | null {
    const top = index * rowHeight;
    if (top < scrollTop) return top;
    if (top + rowHeight > scrollTop + viewHeight) return top + rowHeight - viewHeight;
    return null;
}

/**
 * `rowSelector` finds a rendered row's content, whose height plus `border` (a divider) is the row
 * pitch; the list gives every row that height.
 */
export function useRowWindow(
    scroller: Ref<HTMLElement | null>,
    count: () => number,
    opts: { rowHeight: number; overscan?: number; rowSelector: string; border?: number },
) {
    const rowHeight = ref(opts.rowHeight);
    const top = ref(0);
    const height = ref(0);
    let frame = 0;
    const follow = () => {
        const el = scroller.value;
        if (!el) return;
        top.value = el.scrollTop;
        height.value = el.clientHeight;
        const row = el.querySelector<HTMLElement>(opts.rowSelector);
        if (row && row.offsetHeight > 0) rowHeight.value = row.offsetHeight + (opts.border ?? 0);
    };
    useEventListener(scroller, "scroll", () => {
        frame ||= requestAnimationFrame(() => {
            frame = 0;
            follow();
        });
    }, { passive: true });
    // The border box: the content box of a list padded to its full height stays 0 whatever its size.
    useResizeObserver(scroller, follow, { box: "border-box" });
    watch(count, () => void Promise.resolve().then(follow));

    const win = computed(() => rowWindow(count(), rowHeight.value, top.value, height.value, opts.overscan ?? 8));

    /** Bring row `index` into view (it is rendered once the window has followed). */
    function reveal(index: number) {
        const el = scroller.value;
        if (!el || index < 0) return;
        const to = scrollForRow(index, rowHeight.value, el.scrollTop, el.clientHeight || FALLBACK_VIEW);
        if (to === null) return;
        el.scrollTop = to;
        top.value = to;
    }

    return { win, rowHeight, reveal, follow };
}
