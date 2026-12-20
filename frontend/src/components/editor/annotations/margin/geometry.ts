/**
 * What the Review panel's aligned cards (ADR 11 §2a) line up with: the editor of the active file
 * (cards level with their lines, `editorGeometry` over `useMarginGeometry`) or, in the *PDF* layout,
 * the PDF of the whole document (cards level with where their passages are typed, `usePdfGeometry`,
 * ADR 5 §1). Layout, banding, focus and the cards are `AlignedCards`'s own; only these answers differ.
 * Positions are measured on screen, so the cards line up wherever the panel sits. Owner: R5.
 */
import { computed, onBeforeUnmount, ref, shallowRef, watch, type Ref } from "vue";
import type { PdfViewerGeometry } from "@/components/pdf/geometry";
import type { MarginEntry } from "@/lib/annotations/marginEntries";
import { inDocumentOrder } from "@/lib/annotations/marginNav";
import { comparePlaces, placeTop, type PdfPlace } from "@/lib/annotations/pdfPlaces";
import type { useMarginGeometry } from "./useMarginGeometry";

export interface MarginGeometry {
    /** Something to align to exists (an editor bound, a PDF laid out). */
    bound: Readonly<Ref<boolean>>;
    /** Bumped when lines may have moved (the layout is computed again). */
    tick: Readonly<Ref<number>>;
    /** Where the content's top is, relative to the margin body (px). */
    offset: Readonly<Ref<number>>;
    /** The content is scrolled to its end (wheel deltas then move the cards themselves). */
    atEnd: Readonly<Ref<boolean>>;
    /** Visible height of the margin body. */
    height: Readonly<Ref<number>>;
    /** Top of the entry's line in the content (px), or null while it has none. */
    topOf(e: MarginEntry): number | null;
    /** Bring the entry's passage into view. */
    reveal(e: MarginEntry): void;
    /** The entries in reading order (previous / next). */
    order(entries: readonly MarginEntry[]): MarginEntry[];
    scrollBy(dy: number): void;
    /** Height of the content's view (page-wise wheel deltas). */
    pageHeight(): number;
}

/** The editor of one file: an entry's line is the top of its passage's (wrapped) line. */
export function editorGeometry(
    geo: ReturnType<typeof useMarginGeometry>,
    posOf: (e: MarginEntry) => number,
    placed: () => boolean,
): MarginGeometry {
    return {
        bound: computed(() => !!geo.editor.value),
        tick: geo.tick,
        offset: geo.offset,
        atEnd: geo.atEnd,
        height: geo.height,
        topOf: (e) => (placed() ? geo.lineTop(posOf(e)) : null),
        reveal: (e) => geo.scrollTo(posOf(e)),
        order: (entries) => inDocumentOrder(entries, posOf),
        scrollBy: geo.scrollBy,
        pageHeight: geo.pageHeight,
    };
}

/** About one line of text at 100 %, for revealing a spot (PDF points). */
const LINE_PT = 12;

/** Follows the viewer's scroll and size: where the page column's top is relative to the margin body. */
function usePdfScroll(viewer: Readonly<Ref<PdfViewerGeometry | null>>, body: Ref<HTMLElement | null>, relayoutOn: () => unknown) {
    const tick = ref(0);
    const offset = ref(0);
    const atEnd = ref(false);
    const height = ref(0);
    const scroller = () => viewer.value?.scroller.value ?? null;
    let frame = 0;

    function measure() {
        const s = scroller();
        const b = body.value;
        if (!s || !b) return;
        offset.value = s.getBoundingClientRect().top - s.scrollTop - b.getBoundingClientRect().top;
        height.value = b.clientHeight;
        atEnd.value = s.scrollTop >= s.scrollHeight - s.clientHeight - 1;
    }
    function schedule(relayout = false) {
        if (relayout) tick.value++;
        if (!frame) frame = requestAnimationFrame(() => ((frame = 0), measure()));
    }
    const onScroll = () => schedule();
    const resize = new ResizeObserver(() => schedule(true));
    const observe = (el: HTMLElement | null | undefined, old: HTMLElement | null | undefined) => {
        if (old) resize.unobserve(old);
        if (el) resize.observe(el);
        schedule(true);
    };
    watch(scroller, (s, old) => {
        old?.removeEventListener("scroll", onScroll);
        s?.addEventListener("scroll", onScroll, { passive: true });
        observe(s, old);
    }, { immediate: true });
    watch(body, observe, { immediate: true });
    watch(relayoutOn, () => schedule(true));
    onBeforeUnmount(() => {
        scroller()?.removeEventListener("scroll", onScroll);
        resize.disconnect();
        cancelAnimationFrame(frame);
    });
    return { tick, offset, atEnd, height, scroller };
}

/**
 * The PDF of the whole document: an entry's line is the top of its passage's first line in the PDF
 * (`places`, by item id), at the viewer's zoom; the viewer's scroll moves the cards.
 */
export function usePdfGeometry(rail: PdfRail, body: Ref<HTMLElement | null>): MarginGeometry {
    const { viewer, places } = rail;
    const view = usePdfScroll(viewer, body, () => [viewer.value?.tops.value, viewer.value?.scale.value, viewer.value?.ready.value, places.value]);
    const at = (e: MarginEntry) => places.value.get(e.key);
    let reveals = 0;

    function topIn(place: PdfPlace | null | undefined): number | null {
        const v = viewer.value;
        return v?.ready.value && place ? placeTop(place, v.tops.value, v.scale.value) : null;
    }
    const topOf = (e: MarginEntry) => topIn(at(e));

    return {
        bound: computed(() => !!viewer.value?.ready.value),
        tick: view.tick,
        offset: view.offset,
        atEnd: view.atEnd,
        height: view.height,
        topOf,
        reveal(e) {
            const top = topOf(e);
            const v = viewer.value;
            if (top !== null && v) v.reveal(`${e.key}:${++reveals}`, top, top + LINE_PT * v.scale.value);
        },
        order: (entries) => entries.filter((e) => at(e)).sort((a, b) => comparePlaces(at(a)!, at(b)!)),
        scrollBy(dy) {
            const s = view.scroller();
            if (s) s.scrollTop += dy;
        },
        pageHeight: () => view.scroller()?.clientHeight ?? 0,
    };
}

/** What the PDF pane gives the aligned cards: the viewer's geometry and where every item sits in the PDF. */
export interface PdfRail {
    viewer: Readonly<Ref<PdfViewerGeometry | null>>;
    places: Readonly<Ref<ReadonlyMap<string, PdfPlace>>>;
}

/** Set by the PDF pane while it shows the PDF here (not in its window): the *PDF* layout aligns to it. */
export const pdfRail = shallowRef<PdfRail | null>(null);
