/**
 * The viewer's two kinds of reveal goals (reveal.ts), located in the scroller's content:
 * - a source mark: its painted boxes once its page is rendered (`exact`), before that its SyncTeX
 *   boxes on the page's box (which exists for every page, mounted or not, pageWindow.ts);
 * - a citation focus: its painted highlight once there (the jump to its page is the first step).
 */
import { firstSpan, type PdfMark } from "./mark";
import type { RevealGoal } from "./reveal";

type Span = { top: number; bottom: number };

/** An element's vertical extent in `root`'s scrolled content (px). */
function extent(el: Element, root: HTMLElement): Span {
    const r = el.getBoundingClientRect();
    const top = r.top - root.getBoundingClientRect().top + root.scrollTop;
    return { top, bottom: top + r.height };
}

/** The union of the elements' extents, or null without any. */
function union(els: Iterable<Element>, root: HTMLElement): Span | null {
    let out: Span | null = null;
    for (const el of els) {
        const s = extent(el, root);
        out = out ? { top: Math.min(out.top, s.top), bottom: Math.max(out.bottom, s.bottom) } : s;
    }
    return out;
}

export function markGoal(m: PdfMark, root: () => HTMLElement | null, pageEl: (n: number) => HTMLElement | null, scale: () => number): RevealGoal {
    return {
        key: `mark:${m.nonce}`,
        locate() {
            const r = root();
            const span = firstSpan(m);
            const page = span && pageEl(span.page);
            if (!r || !span || !page) return null;
            const painted = union(page.querySelectorAll(".pdf-mark"), r);
            if (painted) return { ...painted, exact: true };
            const top = extent(page, r).top;
            return { top: top + span.top * scale(), bottom: top + span.bottom * scale() };
        },
    };
}

export function focusGoal(nonce: number, pageNumber: number, root: () => HTMLElement | null, pageEl: (n: number) => HTMLElement | null): RevealGoal {
    return {
        key: `focus:${nonce}`,
        locate() {
            const r = root();
            const page = pageEl(pageNumber);
            if (!r || !page) return null;
            return union(page.querySelectorAll(".pdf-evidence"), r) ?? union(page.querySelectorAll(".pdf-cite"), r);
        },
    };
}
