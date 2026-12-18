/**
 * The card of a citation in the manuscript PDF (docs/develop/architecture.md, "Zoom and links"):
 * hovering a citation shows the cited paper as the editor's hover over a `\cite` key does
 * (citeCardOf). Which key a citation stands for comes from hyperref's link to `cite.<key>`
 * (citeKeyOf); a document without hyperref's links falls back to the bracketed label under the
 * pointer ("[10]"), SyncTeX's source line at that point and the one `\cite` on that line (several on
 * the line: no card rather than a wrong one). Timing: hoverCard.ts.
 */
import { onScopeDispose, shallowRef } from "vue";
import { useEventListener } from "@vueuse/core";
import { citeKeyOf, type LinkTarget } from "@/components/pdf/pdfLinks";
import { createHoverCard } from "@/components/pdf/hoverCard";
import type { CiteCardData } from "../latex/citeCard";
import type { KeySite } from "../latex/structure";
import { citeLabelAt, pdfPointOf } from "./textAtPoint";
import type { PagePoint } from "@/components/pdf/selection";

/** The keys of the one `\cite` on a source line, or null for none or several (ambiguous). */
export function citeKeysOnLine(cites: readonly KeySite[], line: number): string[] | null {
    const on = cites.filter((c) => c.line === line);
    return on.length === 1 && on[0].keys.length ? on[0].keys : null;
}

/** A shown card: the cited entries and the citation's box on screen. */
export interface CiteCardShown {
    entries: CiteCardData[];
    box: DOMRect;
}

interface Target {
    id: string;
    box: DOMRect;
    keys(): Promise<string[] | null>;
}

export function useCiteHover(opts: {
    /** The cards of the keys (the project's bibliography). */
    entries(keys: string[]): Promise<CiteCardData[]>;
    /** The keys cited at a point of a page by SyncTeX (fallback without hyperref links); absent: no fallback. */
    keysAt?(point: PagePoint): Promise<string[] | null>;
    /** The viewer's zoom (a pointer's page point). */
    scale(): number;
}) {
    const card = shallowRef<CiteCardShown | null>(null);
    let shownFor: Target | null = null;

    async function show(t: Target | null) {
        shownFor = t;
        if (!t) return void (card.value = null);
        const keys = await t.keys().catch(() => null);
        const entries = keys?.length ? await opts.entries(keys) : [];
        if (shownFor === t) card.value = entries.length ? { entries, box: t.box } : null;
    }
    const ctl = createHoverCard<Target>({
        later: (fn, ms) => {
            const timer = window.setTimeout(fn, ms);
            return () => window.clearTimeout(timer);
        },
        show: (t) => void show(t),
    });

    /** PdfViewer's `linkHover`: a citation link shows its paper, any other link none. */
    function onLinkHover(target: LinkTarget | null, box: DOMRect | null) {
        const key = citeKeyOf(target);
        if (key && box) ctl.enter({ id: `cite:${key}:${Math.round(box.top)}:${Math.round(box.left)}`, box, keys: async () => [key] });
        else ctl.leave();
    }

    /** Pointer moves over the PDF: the fallback for citations without a link. */
    function onPointerMove(e: PointerEvent) {
        const el = e.target as HTMLElement | null;
        if (e.buttons || el?.closest("[data-pdf-links]")) return; // a link answers for itself
        const label = opts.keysAt ? citeLabelAt(e.clientX, e.clientY) : null;
        const point = label && pdfPointOf(e, opts.scale());
        if (!label || !point) return ctl.leave();
        const id = `label:${point.page}:${label.label}:${Math.round(label.box.top)}:${Math.round(label.box.left)}`;
        ctl.enter({ id, box: label.box, keys: () => opts.keysAt!(point) });
    }

    // Scrolling moves the citation away from its card, Escape closes it.
    useEventListener(document, "scroll", () => ctl.current() && ctl.dismiss(), { capture: true, passive: true });
    useEventListener(document, "keydown", (e: KeyboardEvent) => e.key === "Escape" && ctl.current() && ctl.dismiss());
    onScopeDispose(() => ctl.dismiss());

    return {
        card,
        onLinkHover,
        onPointerMove,
        onPointerLeave: () => ctl.leave(),
        cardEnter: () => ctl.cardEnter(),
        cardLeave: () => ctl.cardLeave(),
        dismiss: () => ctl.dismiss(),
    };
}
