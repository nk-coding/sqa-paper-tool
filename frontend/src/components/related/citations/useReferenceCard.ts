/**
 * The reference card over a citation marker (ADR 12 §3, §4): hovering a marker in a paper's PDF or a
 * marker pill in evidence text shows which work it means, after the hover delay of the manuscript's
 * citation card (hoverCard.ts); a click pins it; on a phone a tap opens it as a sheet. The paper's
 * markers and references are loaded once per paper (`paperCitations`).
 */
import { onScopeDispose, ref, shallowRef } from "vue";
import { useEventListener } from "@vueuse/core";
import { createHoverCard } from "@/components/pdf/hoverCard";
import { pdfPointOf } from "@/components/editor/pdf/textAtPoint";
import { markerLabel, markersAt, type PaperCitations, type PaperReference } from "@/lib/paperCitations";
import { useViewport } from "@/lib/viewport";
import { useRelated } from "../context";

/** A shown card: the references a marker names, where it is, and what it was opened from. */
export interface ReferenceCardShown {
    paperId: string;
    label: string;
    references: PaperReference[];
    box: DOMRect;
    /** Opened from a marker in the paper's own PDF (its reference list is on screen). */
    inPdf: boolean;
    /** The citing sentence's item key (what the quote search looks for in the cited work). */
    sentence: string;
    /** Opened from a claim's evidence: what is found in the cited work is proposed for this claim. */
    claimId: string | null;
}

/** Where a marker pill is: the paper and sentence it is in, and the claim whose evidence that is. */
export interface PillAt {
    paperId: string;
    sentence: string;
    claimId: string | null;
}

interface Target {
    id: string;
    /** What the marker is in: a scroll that moves it closes an unpinned card. */
    anchor: Element;
    load(): Promise<ReferenceCardShown | null>;
}

const loaded = new Map<string, Promise<PaperCitations>>();

/** A paper's markers and references, loaded once per project and paper (`forgetCitations` reloads). */
export function paperCitations(projectId: string, paperId: string, load: () => Promise<PaperCitations>): Promise<PaperCitations> {
    const key = `${projectId}:${paperId}`;
    let p = loaded.get(key);
    if (!p) {
        p = load().catch((e: unknown) => {
            loaded.delete(key);
            throw e;
        });
        loaded.set(key, p);
    }
    return p;
}

/** The project's papers changed (one added): references may match a paper now. */
export function forgetCitations(projectId: string): void {
    for (const key of [...loaded.keys()]) if (key.startsWith(`${projectId}:`)) loaded.delete(key);
}

export function useReferenceCard() {
    const ctx = useRelated();
    const { phone } = useViewport();
    const card = shallowRef<ReferenceCardShown | null>(null);
    const pinned = ref(false);
    let shownFor: Target | null = null;

    const citations = (paperId: string) => {
        const api = ctx.api.value;
        const project = ctx.projectId.value;
        // Share-link guests read no paper content, so they get no cards (ADR 12 §7).
        return api && project && !ctx.guest ? paperCitations(project, paperId, () => api.citations(paperId)) : Promise.reject(new Error("no project"));
    };

    async function show(t: Target | null) {
        shownFor = t;
        if (!t) return void ((card.value = null), (pinned.value = false));
        const shown = await t.load().catch(() => null);
        if (shownFor === t) card.value = shown;
    }
    const ctl = createHoverCard<Target>({
        later: (fn, ms) => {
            const timer = window.setTimeout(fn, ms);
            return () => window.clearTimeout(timer);
        },
        show: (t) => void show(t),
    });

    /** The card for references `refKeys` of `paperId`'s list. */
    function target(paperId: string, refKeys: string[], marker: string, anchor: Element, box: DOMRect, from: { inPdf: boolean; sentence: string; claimId: string | null }): Target {
        return {
            anchor,
            id: `${paperId}:${refKeys.join(",")}:${Math.round(box.top)}:${Math.round(box.left)}`,
            async load() {
                const data = await citations(paperId);
                const references = refKeys.map((k) => data.references.find((r) => r.key === k)).filter((r): r is PaperReference => !!r);
                return references.length ? { paperId, label: markerLabel(marker), references, box, ...from } : null;
            },
        };
    }

    /** Papers whose citations have arrived: a click is hit-tested at once (it may have to stop a link). */
    const ready = new Map<string, PaperCitations>();
    function prefetch(paperId: string): Promise<PaperCitations | null> {
        return citations(paperId).then((d) => (ready.set(paperId, d), d), () => null);
    }

    /** The marker under the pointer in `paperId`'s PDF, as a card target. */
    function pdfTarget(data: PaperCitations | null, paperId: string, e: MouseEvent, scale: number): Target | null {
        const point = pdfPointOf(e, scale);
        const hit = data && point ? markersAt(data.markers, point.page, point.x, point.y) : [];
        if (!hit.length) return null;
        const page = (e.target as HTMLElement).closest("[data-page]")!.getBoundingClientRect();
        const [x0, y0, x1, y1] = hit[0].rects[0];
        const box = new DOMRect(page.left + x0 * scale, page.top + y0 * scale, (x1 - x0) * scale, (y1 - y0) * scale);
        const pageEl = (e.target as HTMLElement).closest("[data-page]")!;
        return target(paperId, hit.map((m) => m.ref_key), hit[0].marker, pageEl, box, { inPdf: true, sentence: hit[0].sentence, claimId: null });
    }

    let moveSeq = 0;
    /** Pointer moves over a paper's PDF: a marker under it shows its card (no buttons pressed). */
    async function onPdfPointerMove(paperId: string, e: PointerEvent, scale: number) {
        if (e.buttons || phone.value || pinned.value) return;
        const seq = ++moveSeq;
        const t = pdfTarget(ready.get(paperId) ?? (await prefetch(paperId)), paperId, e, scale);
        if (seq !== moveSeq) return;
        if (t) ctl.enter(t);
        else ctl.leave();
    }

    /**
     * A click on a marker in the PDF (capture phase) pins its card; elsewhere it closes a pinned one. A
     * link of the PDF on the marker still follows on the desktop (the card is the hover there); on a
     * phone, which has no hover, the tap opens the card instead.
     */
    function onPdfClick(paperId: string, e: MouseEvent, scale: number) {
        if (window.getSelection()?.toString()) return;
        const onLink = !!(e.target as HTMLElement).closest("[data-pdf-link]");
        const t = onLink && !phone.value ? null : pdfTarget(ready.get(paperId) ?? null, paperId, e, scale);
        if (t) {
            if (onLink) (e.preventDefault(), e.stopPropagation());
            pin(t);
        } else if (pinned.value && !onLink) dismiss();
    }

    function pin(t: Target) {
        ctl.dismiss();
        pinned.value = true;
        void show(t);
    }

    /** A marker pill in evidence text: hover shows, a click (tap) pins. */
    const pill = {
        enter(at: PillAt, refKeys: string[], marker: string, el: HTMLElement) {
            if (phone.value || pinned.value) return;
            ctl.enter(target(at.paperId, refKeys, marker, el, el.getBoundingClientRect(), { inPdf: false, sentence: at.sentence, claimId: at.claimId }));
        },
        leave: () => !pinned.value && ctl.leave(),
        click(at: PillAt, refKeys: string[], marker: string, el: HTMLElement) {
            pin(target(at.paperId, refKeys, marker, el, el.getBoundingClientRect(), { inPdf: false, sentence: at.sentence, claimId: at.claimId }));
        },
    };

    function dismiss() {
        pinned.value = false;
        ctl.dismiss();
        void show(null);
    }

    // A scroll that moves the marker leaves its hover card behind (another pane scrolling does not); Escape closes any.
    const moves = (e: Event) => !!shownFor && (e.target === document || (e.target instanceof Node && e.target.contains(shownFor.anchor)));
    useEventListener(document, "scroll", (e: Event) => card.value && !pinned.value && !phone.value && moves(e) && dismiss(), { capture: true, passive: true });
    useEventListener(document, "keydown", (e: KeyboardEvent) => e.key === "Escape" && card.value && dismiss());
    onScopeDispose(() => ctl.dismiss());

    return {
        card,
        pinned,
        phone,
        prefetch,
        onPdfPointerMove,
        onPdfClick,
        onPointerLeave: () => !pinned.value && ctl.leave(),
        pill,
        cardEnter: () => ctl.cardEnter(),
        cardLeave: () => !pinned.value && ctl.cardLeave(),
        dismiss,
    };
}
