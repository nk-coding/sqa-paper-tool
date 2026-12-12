import { computed, ref } from "vue";
import { mountRange, pageAt, pageBox, pageTops } from "./pageWindow";
import type { PageSize } from "./usePdfDocument";

/**
 * The viewer's side of pageWindow.ts: follows the scroller (`follow`, called once per frame at
 * most) and says which pages are mounted as `PdfPage`s. `pinned` pages stay mounted wherever the
 * reader is (the citation focus and the active search hit: their page component remembers that it
 * has already scrolled to them, and must not do it again after a remount).
 */
export function usePageWindow(opts: {
    count: () => number;
    sizeOf: (n: number) => PageSize;
    scale: () => number;
    pinned: () => (number | null | undefined)[];
}) {
    const viewTop = ref(0);
    const viewHeight = ref(0);
    const tops = computed(() => pageTops(opts.count(), opts.sizeOf, opts.scale()));
    const range = computed(() => mountRange(tops.value, viewTop.value, viewHeight.value));
    // Numbers, so the column re-renders when the window moves by a page, not on every scroll frame.
    const from = computed(() => range.value.from);
    const to = computed(() => range.value.to);
    const pinned = computed(() => new Set(opts.pinned().filter((n): n is number => !!n)));

    function mounted(n: number): boolean {
        return (n >= from.value && n <= to.value) || pinned.value.has(n);
    }

    /** Read the scroller's position and height (after a scroll, a resize, a new document). */
    function follow(el: HTMLElement | null) {
        if (!el) return;
        viewTop.value = el.scrollTop;
        viewHeight.value = el.clientHeight;
    }

    /** The page at `share` (0..1) of the viewport's height. */
    const pageAtView = (share: number) => pageAt(tops.value, viewTop.value + viewHeight.value * share);

    return { mounted, follow, pageAtView, box: (n: number) => pageBox(opts.sizeOf(n), opts.scale()), from, to, tops };
}
