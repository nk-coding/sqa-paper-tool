import type { ClassValue } from "clsx";
import { clsx } from "clsx";
import { twMerge } from "tailwind-merge";

export function cn(...inputs: ClassValue[]) {
    return twMerge(clsx(inputs));
}

const SCROLLS = new Set(["auto", "scroll", "overlay"]);

/** The nearest ancestor of `el` that scrolls vertically (overflow-y auto/scroll), or null. */
export function scrollParent(el: Element): HTMLElement | null {
    for (let p = el.parentElement; p; p = p.parentElement) {
        if (SCROLLS.has(getComputedStyle(p).overflowY)) return p;
    }
    return null;
}

export interface ScrollIntoContainerOptions {
    /** Vertical alignment, as `scrollIntoView`'s `block`. Horizontally: nearest. */
    block?: "start" | "center" | "end" | "nearest";
    behavior?: ScrollBehavior;
    /** The box to scroll; default: the nearest scrolling ancestor. */
    container?: HTMLElement | null;
    /** Room (px) kept between the element and the edge it is aligned to (start, end, nearest),
     *  as CSS `scroll-margin`. Default 0. */
    margin?: number;
}

/**
 * `scrollIntoView`, but only ONE box scrolls: the element's own scroller.
 * The native call scrolls every ancestor that can be scrolled — including an
 * `overflow: hidden` shell and the page itself — and a jump inside one column
 * would shift the whole app out of the window.
 */
export function scrollIntoContainer(el: Element, opts: ScrollIntoContainerOptions = {}): void {
    const box = opts.container ?? scrollParent(el);
    if (!box) return;
    const c = box.getBoundingClientRect();
    const r = el.getBoundingClientRect();
    const viewTop = c.top + box.clientTop;
    const viewLeft = c.left + box.clientLeft;
    const y = r.top - viewTop + box.scrollTop; // element top in the box's content
    const x = r.left - viewLeft + box.scrollLeft;
    const h = box.clientHeight;
    const w = box.clientWidth;
    const m = opts.margin ?? 0;

    let top = box.scrollTop;
    switch (opts.block ?? "start") {
        case "start":
            top = y - m;
            break;
        case "center":
            top = y - (h - r.height) / 2;
            break;
        case "end":
            top = y - h + r.height + m;
            break;
        case "nearest":
            if (r.top < viewTop + m) top = y - m;
            else if (r.bottom > viewTop + h - m) top = r.height > h - 2 * m ? y - m : y - h + r.height + m;
            break;
    }
    let left = box.scrollLeft;
    if (r.left < viewLeft) left = x;
    else if (r.right > viewLeft + w) left = r.width > w ? x : x - w + r.width;

    top = Math.max(0, Math.round(top));
    left = Math.max(0, Math.round(left));
    if (top === box.scrollTop && left === box.scrollLeft) return;
    if (typeof box.scrollTo === "function") box.scrollTo({ top, left, behavior: opts.behavior ?? "auto" });
    else {
        box.scrollTop = top;
        box.scrollLeft = left;
    }
}
