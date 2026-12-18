import { nextTick, type Ref } from "vue";
import { useEventListener } from "@vueuse/core";
import { pageAt } from "./pageWindow";
import { anchorOn, midpoint, scrollKeeping, wheelZoom, type ContentBox, type ViewPoint, type ZoomAnchor } from "./zoomAnchor";

/** Safari's trackpad pinch (it sends no Ctrl+wheel): not in lib.dom. */
interface GestureEvent extends UIEvent {
    scale: number;
    clientX: number;
    clientY: number;
}

/** An element's box in `root`'s scrolled content (px). */
function contentBox(el: HTMLElement, root: HTMLElement): ContentBox {
    const r = el.getBoundingClientRect();
    const base = root.getBoundingClientRect();
    return { left: r.left - base.left + root.scrollLeft, top: r.top - base.top + root.scrollTop, width: r.width, height: r.height };
}

/**
 * The viewer's zoom around a point (zoomAnchor.ts): `around(client, change)` changes the zoom and
 * scrolls so that the place under `client` (a pointer, client px) or, with null, at the centre of the
 * view stays put. Ctrl+wheel and trackpad pinch (Chrome, Firefox: Ctrl+wheel; Safari: gesture events)
 * zoom around the pointer, a two-finger touch pinch around the fingers' midpoint.
 */
export function usePdfZoom(opts: {
    host: Ref<HTMLElement | null>;
    scroller: Ref<HTMLElement | null>;
    scale: Ref<number>;
    setScale(v: number): void;
    tops: () => Float64Array;
    pageEl(n: number): HTMLElement | null;
    /** The reader chose a zoom (the page no longer follows the column's width). */
    chosen(): void;
}) {
    function anchorAt(root: HTMLElement, client: { x: number; y: number } | null): ZoomAnchor | null {
        const base = root.getBoundingClientRect();
        const at: ViewPoint = client
            ? { x: client.x - base.left, y: client.y - base.top }
            : { x: root.clientWidth / 2, y: root.clientHeight / 2 };
        const page = pageAt(opts.tops(), root.scrollTop + at.y);
        const el = opts.pageEl(page);
        return el ? anchorOn(page, contentBox(el, root), at, { x: root.scrollLeft, y: root.scrollTop }) : null;
    }

    /** Change the zoom (`change`) keeping the place under `client` (null: the view's centre) where it is. */
    async function around(client: { x: number; y: number } | null, change: () => void) {
        const root = opts.scroller.value;
        const anchor = root ? anchorAt(root, client) : null;
        change();
        if (!root || !anchor) return;
        await nextTick(); // the column is laid out at the new zoom
        const el = opts.pageEl(anchor.page);
        if (!el) return;
        const to = scrollKeeping(anchor, contentBox(el, root));
        root.scrollLeft = to.x;
        root.scrollTop = to.y;
    }

    // Ctrl+wheel (and Chrome/Firefox trackpad pinch): one zoom step per frame, around the pointer.
    let pending = 0;
    let wheelRaf = 0;
    let pointer = { x: 0, y: 0 };
    useEventListener(opts.host, "wheel", (e: WheelEvent) => {
        if (!e.ctrlKey) return;
        e.preventDefault();
        opts.chosen();
        pending = wheelZoom(pending || opts.scale.value, e.deltaY);
        pointer = { x: e.clientX, y: e.clientY };
        if (wheelRaf) return;
        wheelRaf = requestAnimationFrame(() => {
            wheelRaf = 0;
            const next = pending;
            pending = 0;
            void around(pointer, () => opts.setScale(next));
        });
    }, { passive: false });

    usePinch(opts, around);
    return { around };
}

/** Two-finger touch pinch and Safari's gesture events: the zoom follows the fingers, around their midpoint. */
function usePinch(
    opts: { host: Ref<HTMLElement | null>; scale: Ref<number>; setScale(v: number): void; chosen(): void },
    around: (client: { x: number; y: number } | null, change: () => void) => Promise<void>,
) {
    let pinchDist = 0;
    let pinchScale = 1;
    const dist = (l: TouchList) => Math.hypot(l[0].clientX - l[1].clientX, l[0].clientY - l[1].clientY);
    useEventListener(opts.host, "touchstart", (e: TouchEvent) => {
        if (e.touches.length !== 2) return;
        pinchDist = dist(e.touches);
        pinchScale = opts.scale.value;
    }, { passive: false });
    useEventListener(opts.host, "touchmove", (e: TouchEvent) => {
        if (e.touches.length !== 2 || !pinchDist) return;
        e.preventDefault();
        opts.chosen();
        const next = (pinchScale * dist(e.touches)) / pinchDist;
        void around(midpoint(e.touches[0], e.touches[1]), () => opts.setScale(next));
    }, { passive: false });
    useEventListener(opts.host, "touchend", (e: TouchEvent) => {
        if (e.touches.length < 2) pinchDist = 0;
    });

    let gestureScale = 1;
    useEventListener(opts.host, "gesturestart", (e: Event) => {
        e.preventDefault();
        gestureScale = opts.scale.value;
    }, { passive: false });
    useEventListener(opts.host, "gesturechange", (e: Event) => {
        const g = e as GestureEvent;
        e.preventDefault();
        opts.chosen();
        void around({ x: g.clientX, y: g.clientY }, () => opts.setScale(gestureScale * g.scale));
    }, { passive: false });
}
