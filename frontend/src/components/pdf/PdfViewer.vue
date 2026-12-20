<script setup lang="ts">
/**
 * One PDF (thesis or Stellungnahme): a window of mounted pages around the view
 * (the rest are boxes of the right size, see pageWindow.ts), each rendered
 * lazily with a text layer,
 * fit-width by default, zoom (buttons, Ctrl+plus/minus/0, Ctrl+wheel, pinch: around the pointer, see
 * usePdfZoom.ts), page input,
 * Ctrl/Cmd+F search, current-page tracking into the pdf store, citation focus
 * (jump + highlight the quote), and quoting a selection into the chat.
 *
 * Port of mpa-corpus' PdfReader. The panel keeps both viewers mounted and shows
 * one (`active`), so a hidden viewer must not measure itself: it waits to fit
 * and to apply a focus until it is shown.
 */
import { computed, nextTick, onBeforeUnmount, ref, watch } from "vue";
import { useI18n } from "vue-i18n";
import { onKeyStroke, useEventListener, useResizeObserver } from "@vueuse/core";
import { FileX, LoaderCircle } from "@lucide/vue";
import { Button } from "@/components/ui/button";
import { scrollIntoContainer } from "@/lib/utils";
import { usePdfStore } from "@/stores/pdf";
import PdfPage from "./PdfPage.vue";
import PdfSearchBar from "./PdfSearchBar.vue";
import { isEditable, useKeyboardOwner } from "@/components/common/find/keyboardOwner";
import PdfToolbar from "./PdfToolbar.vue";
import ScrollThumb from "./ScrollThumb.vue";
import SelectionPopover from "./SelectionPopover.vue";
import { firstSpan, itemMarksByPage, type ItemMark, type PageItemMark, type PdfMark } from "./mark";
import type { PdfViewerGeometry } from "./geometry";
import { createReveal, isScrollKey, type RevealGoal } from "./reveal";
import { focusGoal, markGoal } from "./revealGoals";
import { cleanPdfSelection, pagesOfRange, selectionBarPlace, selectionEnds, type PdfSelection } from "./selection";
import { CONTEXT_DRAG_MIME, useSelectionDrag, type SelectedPassage } from "./selectionDrag";
import { COLUMN_PAD, PAGE_GAP, fitWidthScale } from "./pageWindow";
import { usePageWindow } from "./usePageWindow";
import { usePdfDocument } from "./usePdfDocument";
import { usePdfZoom } from "./usePdfZoom";
import { resolveDest, type DestPlace, type LinkTarget } from "./pdfLinks";

const props = defineProps<{
    /** Key of the document in the pdf store (the paper id). */
    kind: string;
    /** Label used in copied quotes (e.g. the paper ref). */
    label?: string;
    /** The PDF's URL, or null while there is none. */
    url: string | null;
    /** Whether this viewer is the one showing (the panel keeps both mounted). */
    active: boolean;
    /** File name for the download link. */
    filename?: string;
    /** A replaced document (new `url`) keeps the zoom and the scroll position — for a PDF
     *  that is rebuilt in place (the writing editor). Default: fit width, page 1. */
    keepView?: boolean;
    /** A source passage to mark (SyncTeX boxes of the selected margin item / Verify claim). */
    mark?: PdfMark | null;
    /** Review items to mark faintly (the rail beside the PDF): hovering one emits `itemHover`, clicking it `itemClick`. */
    items?: readonly ItemMark[];
    /** A phone (ADR 7): a selection is made by touch (it settles without a pointer-up, so it is read when
     *  it stops changing) and its bar goes below it, clear of the system's own menu above it. */
    touch?: boolean;
    /** The viewer ends inside a column, not at the sheet's edge (the Claims area's manuscript PDF): one
     *  page gap of the grey desk below the pages' window, so a page cut off at the bottom reads as cut
     *  off by the window, not as a page that runs on. */
    framed?: boolean;
}>();

const { t } = useI18n();
const pdfStore = usePdfStore();
const emit = defineEmits<{
    quote: [{ page_from: number; page_to: number; text: string }];
    /** A text selection starts being dragged out (synchronous: a listener may add drag data). */
    dragPassage: [event: DragEvent, passage: SelectedPassage];
    /** The item mark under the pointer (null: none). */
    itemHover: [key: string | null];
    /** An item mark was clicked (not a text selection). */
    itemClick: [key: string];
    /** The link under the pointer (pdfLinks.ts) and its box on screen, or null (the manuscript's citation card). */
    linkHover: [target: LinkTarget | null, box: DOMRect | null];
}>();

const pdf = usePdfDocument({ url: () => props.url });

const totalPages = computed(() => pdf.numPages.value || 0);
const zoomPct = computed(() => Math.round(pdf.scale.value * 100));
const docLabel = computed(() => props.label ?? props.kind);

function activeLocalFor(pageNumber: number): number {
    const m = pdf.activeMatch.value;
    return m && m.page === pageNumber ? m.local : -1;
}

// ---- Scroll viewport plumbing (page tracking, page jump, fit) -------------
const rootEl = ref<HTMLElement | null>(null);
const stageEl = ref<HTMLElement | null>(null);
const viewportHost = ref<HTMLElement | null>(null);
const scrollRoot = ref<HTMLElement | null>(null);
const pageColumn = ref<HTMLElement | null>(null);
const currentPage = ref(1);

watch(currentPage, (p) => pdfStore.setCurrentPage(props.kind, p));

function pageEl(n: number): HTMLElement | null {
    return scrollRoot.value?.querySelector<HTMLElement>(`[data-page='${n}']`) ?? null;
}

/** Bring page `n` into view with one page gap above it, as page 1 has at the column's top. */
function scrollToPage(n: number, block: ScrollLogicalPosition = "start") {
    const el = pageEl(n);
    if (el) scrollIntoContainer(el, { block, container: scrollRoot.value, margin: PAGE_GAP });
}

let ticking = false;
/** A citation jump scrolls on its own (smoothly, to centre the quote); the
 *  page it went to stays the current page until the reader takes over. */
let trackingPausedUntil = 0;
function resumeTracking() {
    trackingPausedUntil = 0;
}
/** Once per frame: move the window of mounted pages, and track the current page (computed, no layout reads). */
function onScroll() {
    if (selection.value) placeSelection();
    if (ticking || !scrollRoot.value) return;
    ticking = true;
    requestAnimationFrame(() => {
        ticking = false;
        const root = scrollRoot.value;
        pages.follow(root);
        if (!root || !root.clientHeight || Date.now() < trackingPausedUntil) return;
        currentPage.value = pages.pageAtView(0.4);
    });
}
useEventListener(scrollRoot, "scroll", onScroll, { passive: true });
/** Bringing a mark or a citation into view, reliably (reveal.ts); the viewer's own scrolls are not the reader's. */
const reveal = createReveal({
    scrollTop: () => scrollRoot.value?.scrollTop ?? 0,
    viewHeight: () => scrollRoot.value?.clientHeight ?? 0,
    scrollTo(top, smooth) {
        trackingPausedUntil = Date.now() + 1500;
        const motion = smooth && !window.matchMedia("(prefers-reduced-motion: reduce)").matches;
        scrollRoot.value?.scrollTo({ top, behavior: motion ? "smooth" : "auto" });
    },
    now: () => Date.now(),
    later: (fn, ms) => void window.setTimeout(fn, ms),
});
// The reader's own wheel, drag, touch or scroll key: tracking resumes, a pending reveal stops.
// Not a plain click into the page, nor other keys (Verify walks its queue with V/R/S/←/→ while the
// PDF has the focus): neither scrolls.
function readerMoves() {
    opening.value = false;
    resumeTracking();
    reveal.reader();
}
for (const ev of ["wheel", "touchstart"] as const) useEventListener(viewportHost, ev, readerMoves, { passive: true });
useEventListener(viewportHost, "keydown", (e: KeyboardEvent) => isScrollKey(e) && readerMoves(), { passive: true });
let pressedAt: { x: number; y: number } | null = null;
useEventListener(viewportHost, "pointerdown", (e: PointerEvent) => {
    resumeTracking();
    pressedAt = { x: e.clientX, y: e.clientY };
}, { passive: true });
useEventListener(viewportHost, "pointermove", (e: PointerEvent) => {
    if (!pressedAt || !e.buttons) return;
    if (Math.hypot(e.clientX - pressedAt.x, e.clientY - pressedAt.y) < 4) return;
    pressedAt = null; // a drag (the scrollbar, a selection that scrolls): the reader's
    readerMoves();
}, { passive: true });

/** Fitted to the column's width (the default) vs. a zoom somebody chose. A
 *  fitted page follows the column when it is resized; a chosen zoom stays. */
let fitted = true;
let fittedTo = 0;

function fitWidth() {
    const base = pdf.baseSize.value;
    const root = scrollRoot.value;
    // Hidden (v-show) → width 0: fit once shown, via the resize observer.
    if (!base || !root || !root.clientWidth) {
        fitted = true;
        return;
    }
    fittedTo = root.clientWidth;
    pdf.setScale(fitWidthScale(fittedTo, base.width));
    fitted = true;
}

/** Fit now if the column's width moved since the last fit (sync, no observer). */
function refit() {
    const root = scrollRoot.value;
    if (fitted && root && root.clientWidth && root.clientWidth !== fittedTo) fitWidth();
}

/** The toolbar's and the keys' zoom: the place at the centre of the view stays there. */
function zoomIn() {
    fitted = false;
    void zoom.around(null, pdf.zoomIn);
}

function zoomOut() {
    fitted = false;
    void zoom.around(null, pdf.zoomOut);
}

function fitWidthAtCentre() {
    void zoom.around(null, fitWidth);
}

/**
 * Whether the pages are on screen: the viewer is the active one AND its scroller has a size. A viewer
 * inside a hidden view (the editor behind Verify or Related work, a collapsed PDF panel) is `active`
 * but has none; a jump or a mark asked for meanwhile waits for it instead of scrolling a box that
 * is not laid out (and being counted as done).
 */
const onScreen = ref(false);
const showing = computed(() => props.active && onScreen.value);
useResizeObserver(scrollRoot, () => {
    const root = scrollRoot.value;
    onScreen.value = !!root && root.clientWidth > 0 && root.clientHeight > 0;
    refit();
    pages.follow(root);
});

// ---- Zoom around the pointer or the view's centre (usePdfZoom.ts) ---------
const zoom = usePdfZoom({
    host: viewportHost,
    scroller: scrollRoot,
    scale: pdf.scale,
    setScale: pdf.setScale,
    tops: () => pages.tops.value,
    pageEl,
    chosen: () => (fitted = false),
});

// ---- Document lifecycle & focus (citation clicks) ---------------------------

/** The citation highlight this viewer shows, on one page. */
const shownFocus = ref<{ page: number; quote?: string; terms: string[]; rects?: number[][]; nonce: number } | null>(null);
/** Pages mounted as components: a window around the view, plus the focus's and the active hit's page. */
const pages = usePageWindow({
    count: () => pdf.numPages.value,
    sizeOf: pdf.sizeOf,
    scale: () => pdf.scale.value,
    pinned: () => [shownFocus.value?.page, pdf.activeMatch.value?.page],
});
/** A jump requested while the viewer could not perform it (hidden / loading). */
let pendingJump: { page: number; nonce?: number } | null = null;
{
    // A focus that arrived before this viewer existed (or a remount).
    const f = pdfStore.focus;
    if (f && f.kind === props.kind) pendingJump = { page: f.page, nonce: f.nonce };
}
/** Where the first document opens: the page the reader left it at (a remount
 *  keeps the place); a replaced document opens at 1. */
let firstPage = pdfStore.currentPage[props.kind] || 1;

const ready = computed(() => !!pdf.doc.value && !!pdf.baseSize.value);

/**
 * A new document: fit it to the column BEFORE its pages are laid out, so the
 * first frame of the page column is already at the scale it keeps.
 */
/** With `keepView`: the zoom and scroll offsets of the document being replaced. */
let keptView: { fitted: boolean; scale: number; top: number; left: number } | null = null;

/** Re-apply a kept view to the new document (instead of fit + page jump). */
async function restoreView(view: { fitted: boolean; scale: number; top: number; left: number }) {
    if (view.fitted) fitWidth();
    else {
        fitted = false;
        pdf.setScale(view.scale);
    }
    await nextTick();
    const root = scrollRoot.value;
    if (root) {
        root.scrollTop = view.top;
        root.scrollLeft = view.left;
    }
    flushJump();
    flushMark();
}

watch(
    () => pdf.baseSize.value,
    async (base) => {
        if (!base) return;
        const view = keptView;
        keptView = null;
        if (view) return restoreView(view);
        fitWidth();
        await nextTick();
        // A mark to show: its page first (its box is laid out already), the mark itself right after.
        const markPage = props.mark ? firstSpan(props.mark)?.page : undefined;
        if (!pendingJump) pendingJump = { page: markPage ?? firstPage };
        firstPage = 1;
        flushJump();
        flushMark();
    },
);

// Before the document reloads (sync: the old pages are still laid out), remember the view.
watch(
    () => props.url,
    (url, old) => {
        const root = scrollRoot.value;
        reveal.documentChanged();
        // A rebuild keeping the view (keepView) moves on smoothly from where it was; a new document opens at its mark.
        if (!props.keepView || !old) markShown = false;
        keptView = props.keepView && url && old && root && pdf.baseSize.value
            ? { fitted, scale: pdf.scale.value, top: root.scrollTop, left: root.scrollLeft }
            : null;
    },
    { flush: "sync" },
);

// A new file (replaced document): the old highlight means nothing on it.
watch(
    () => props.url,
    () => {
        shownFocus.value = null;
        if (!keptView) currentPage.value = 1;
    },
);

function clampPage(n: number) {
    return Math.min(Math.max(1, Math.floor(n) || 1), totalPages.value || 1);
}

function jumpTo(page: number) {
    const p = clampPage(page);
    currentPage.value = p;
    scrollToPage(p);
    // Pages of a size other than page 1's settle a little after this (each
    // reserves the document's box until its own proxy arrives): re-align once,
    // unless a mark or a citation is being brought into view or the reader scrolled.
    reveal.jumped(() => {
        if (shownFocus.value?.page !== p) scrollToPage(p);
    });
}

/** Perform a pending jump if the viewer can (shown and loaded). */
function flushJump() {
    if (!pendingJump || !showing.value || !ready.value) return;
    const job = pendingJump;
    pendingJump = null;
    refit();
    void nextTick(() => {
        const focus = pdfStore.focus;
        if (job.nonce !== undefined && focus && focus.nonce === job.nonce) {
            const page = clampPage(focus.page);
            trackingPausedUntil = Date.now() + 1500;
            jumpTo(page);
            shownFocus.value = {
                page,
                quote: focus.quote,
                terms: focus.matches ?? [],
                rects: focus.rects,
                nonce: focus.nonce,
            };
            reveal.request(focusGoal(focus.nonce, page, () => scrollRoot.value, pageEl), true);
        } else {
            jumpTo(job.page);
        }
    });
}

watch(
    () => pdfStore.focus?.nonce,
    () => {
        const f = pdfStore.focus;
        if (!f || f.kind !== props.kind) return;
        pendingJump = { page: f.page, nonce: f.nonce };
        // The store switched the tab in the same tick: wait for v-show.
        void nextTick(flushJump);
    },
);

watch(
    showing,
    async (shown) => {
        if (!shown) return;
        await nextTick();
        refit();
        flushJump();
        flushMark();
    },
);

// ---- Source mark (props.mark) ----------------------------------------------
/** Whether this document has shown a mark yet: the first one is put in place at once (switching to the
 *  PDF opens it at the mark, it does not scroll there from page 1); later ones scroll smoothly. */
let markShown = false;
/** Opening at a mark: the pages stay hidden until the mark is drawn and centred, so the PDF appears
 *  once, in place (the SyncTeX estimate may be a line where the drawn sentence is several). */
const opening = ref(false);
const OPENING_MAX_MS = 1000;
function openAt(goal: RevealGoal) {
    opening.value = true;
    const until = performance.now() + OPENING_MAX_MS;
    const step = () => {
        if (!opening.value) return;
        const drawn = reveal.exact(goal);
        if (drawn) reveal.place(goal);
        if (drawn || performance.now() > until) opening.value = false;
        else requestAnimationFrame(step);
    };
    requestAnimationFrame(step);
}
/**
 * Bring a new mark into view once (shown and loaded), unless the reader is scrolling right now;
 * after a pending page jump (the next tick), and settled as the layout changes (reveal.ts).
 */
function flushMark() {
    void nextTick(() => {
        const m = props.mark;
        if (!m || !showing.value || !ready.value) return;
        const page = firstSpan(m)?.page;
        if (page) currentPage.value = page;
        const goal = markGoal(m, () => scrollRoot.value, pageEl, () => pdf.scale.value);
        reveal.request(goal, true, markShown);
        if (!markShown) openAt(goal);
        markShown = true;
    });
}

watch(() => props.mark?.nonce, flushMark);
// Page sizes arrive, the zoom changes: a reveal that has not settled yet follows its target.
watch(pages.tops, () => reveal.layoutChanged(), { flush: "post" });

/** One stable object per page while the mark stays (a new object would repaint the page). */
const markByPage = computed(() => {
    const m = props.mark;
    return new Map((m?.pages ?? []).filter((p) => p.rects.length).map((p) => [p.page, { rects: p.rects, tone: m!.tone, segments: m!.segments, exact: m!.exact, rings: m!.rings }]));
});
const markOn = (n: number) => markByPage.value.get(n) ?? null;
const NO_ITEMS: readonly PageItemMark[] = [];
const itemsByPage = computed(() => itemMarksByPage(props.items ?? []));
const itemsOn = (n: number) => itemsByPage.value.get(n) ?? NO_ITEMS;

// A new query starts at the first hit on or after the page being read, not
// at the top of the document.
watch(pdf.matches, (list) => {
    const i = list.findIndex((m) => m.page >= currentPage.value);
    if (i > 0) pdf.activeIndex.value = i;
});

// Search navigation: make the active hit's page visible so it renders and the
// page can centre the exact hit.
watch(
    () => pdf.activeMatch.value,
    (m) => {
        if (m) scrollToPage(m.page, "nearest");
    },
);

function goPage(n: number) {
    jumpTo(n);
}

// ---- Links into the document (pdfLinks.ts) ----------------------------------
/** A clicked link into the document: its destination at the top of the view, one gap above it. */
async function followLink(target: LinkTarget) {
    const doc = pdf.doc.value;
    if (!doc || target.kind !== "dest") return;
    const place = await resolveDest(doc, target.dest);
    if (place && pdf.doc.value === doc) goToPlace(place);
}

function goToPlace({ page, top }: DestPlace) {
    const root = scrollRoot.value;
    if (!root) return;
    readerMoves(); // the reader's own move: a pending reveal stops
    const y = pages.tops.value[page - 1] + (top ?? 0) * pdf.scale.value - PAGE_GAP;
    root.scrollTo({ top: Math.max(0, y) });
    currentPage.value = page;
}

// ---- In-document search -----------------------------------------------------
const searchOpen = ref(false);
const searchBar = ref<InstanceType<typeof PdfSearchBar> | null>(null);
function openSearch() {
    searchOpen.value = true;
    pdf.ensureText();
    void nextTick(() => searchBar.value?.focus());
}
function toggleSearch() {
    if (searchOpen.value) closeSearch();
    else openSearch();
}
function closeSearch() {
    searchOpen.value = false;
    pdf.query.value = "";
}

/** Whether the keyboard is this viewer's: Ctrl+F from the chat or the editor stays theirs. */
const ownsKeyboard = useKeyboardOwner(rootEl, () => !!props.active);

onKeyStroke("f", (e) => {
    if (!(e.ctrlKey || e.metaKey) || e.shiftKey || e.altKey) return;
    if (!ownsKeyboard()) return;
    e.preventDefault();
    openSearch();
});
// Ctrl/Cmd + plus / minus / 0: zoom in, out, fit the width (the browser's own page zoom stays outside the viewer).
onKeyStroke(["+", "=", "-", "0"], (e) => {
    if (!(e.ctrlKey || e.metaKey) || e.altKey || !ownsKeyboard()) return;
    e.preventDefault();
    if (e.key === "-") zoomOut();
    else if (e.key === "0") fitWidthAtCentre();
    else zoomIn();
});
// n / N (and F3 / Shift+F3): next / previous hit while reading, search open.
onKeyStroke(["n", "N", "F3"], (e) => {
    if (e.ctrlKey || e.metaKey || e.altKey) return;
    if (!searchOpen.value || !pdf.matchCount.value || !ownsKeyboard()) return;
    if (isEditable(document.activeElement)) return;
    e.preventDefault();
    if (e.key === "N" || (e.key === "F3" && e.shiftKey)) pdf.prevMatch();
    else pdf.nextMatch();
});

// ---- Selection → chat context -----------------------------------------------
interface LiveSel {
    text: string;
    from: number;
    to: number;
    range: Range;
}
const selection = ref<LiveSel | null>(null);
const popoverPos = ref<{ x: number; y: number; side: "top" | "bottom" }>({ x: 0, y: 0, side: "bottom" });
const popover = ref<InstanceType<typeof SelectionPopover> | null>(null);
let pointerDown = false;

function readSelection(): LiveSel | null {
    const sel = window.getSelection();
    const root = scrollRoot.value;
    if (!sel || !root || sel.isCollapsed || sel.rangeCount === 0) return null;
    const range = sel.getRangeAt(0);
    if (!root.contains(range.commonAncestorContainer)) return null;
    const text = cleanPdfSelection(sel.toString());
    if (!text) return null;
    const { from, to } = pagesOfRange(range, currentPage.value);
    return { text, from, to, range };
}

/** The bar's size before it has been measured (its first frame). */
const POPOVER_SIZE = { width: 290, height: 32 };
function placeSelection() {
    const s = selection.value;
    const stage = stageEl.value;
    if (!s || !stage) return;
    const base = stage.getBoundingClientRect();
    const lines = Array.from(s.range.getClientRects()).filter((r) => r.width > 0 && r.height > 0);
    const rects = (lines.length ? lines : [s.range.getBoundingClientRect()]).map((r) => ({
        top: r.top - base.top,
        bottom: r.bottom - base.top,
        left: r.left - base.left,
        right: r.right - base.left,
    }));
    const el = popover.value?.$el as HTMLElement | undefined;
    const bar = el?.offsetWidth ? { width: el.offsetWidth, height: el.offsetHeight } : POPOVER_SIZE;
    popoverPos.value = selectionBarPlace(rects, base, bar, props.touch ? "bottom" : "top");
}

function updateSelection() {
    const s = readSelection();
    selection.value = s;
    if (!s) return;
    placeSelection();
    void nextTick(placeSelection); // again with the bar's real width
}

/** The live selection for the `selection-actions` slot, its ends as page points. */
function currentSelection(): PdfSelection | null {
    const s = selection.value;
    return s ? { text: s.text, from: s.from, to: s.to, ...selectionEnds(s.range, pdf.scale.value) } : null;
}

function dropSelection() {
    window.getSelection()?.removeAllRanges();
    selection.value = null;
}

useEventListener(viewportHost, "pointerdown", () => {
    pointerDown = true;
    selection.value = null;
});
// A press ends with pointerup, or with pointercancel when a touch turns into the system's selection.
for (const ev of ["pointerup", "pointercancel"] as const) {
    useEventListener(document, ev, () => {
        if (!pointerDown) return;
        pointerDown = false;
        // The selection settles after pointerup (double/triple click).
        window.setTimeout(updateSelection, 0);
    });
}
/** Touch: the selection's handles move it without pointer events; it is read once it rests. */
const TOUCH_SETTLE_MS = 250;
let settle: ReturnType<typeof setTimeout> | undefined;
onBeforeUnmount(() => clearTimeout(settle));
// A selection that went away (click elsewhere, Escape, typing) takes the bar with it — on touch once
// it rests, as a tap on the bar may clear the system's selection before the tap's click arrives.
useEventListener(document, "selectionchange", () => {
    if (props.touch) {
        clearTimeout(settle);
        if (!pointerDown) settle = setTimeout(updateSelection, TOUCH_SETTLE_MS);
        return;
    }
    if (pointerDown || !selection.value) return;
    if (!readSelection()) selection.value = null;
});
useEventListener(viewportHost, "keyup", (e: KeyboardEvent) => {
    if (e.shiftKey) updateSelection();
});

function addSelectionToChat() {
    const s = selection.value;
    if (!s) return;
    emit("quote", { page_from: s.from, page_to: s.to, text: s.text });
    window.getSelection()?.removeAllRanges();
    selection.value = null;
}

function quoteLabel(from: number, to: number) {
    return to > from
        ? t("pdf.quote.pages", { doc: docLabel.value, from, to })
        : t("pdf.quote.page", { doc: docLabel.value, page: from });
}

async function copySelection() {
    const s = selection.value;
    if (!s) return;
    const text = `„${s.text}“ (${quoteLabel(s.from, s.to)})`;
    try {
        await navigator.clipboard.writeText(text);
    } catch {
        /* clipboard refused (insecure context) — nothing sensible to do */
    }
}

/** Dragging the selection: carries the ContextItem next to the plain text, so
 *  a drop on the chat composer can add it as context with its pages. */
useSelectionDrag(
    scrollRoot,
    (range) => {
        const { from, to } = pagesOfRange(range, currentPage.value);
        return { pageFrom: from, pageTo: to };
    },
    (event, passage) => {
        selection.value = null;
        event.dataTransfer?.setData(
            CONTEXT_DRAG_MIME,
            JSON.stringify({
                kind: props.kind,
                page_from: passage.pageFrom,
                page_to: passage.pageTo,
                text: passage.text,
            }),
        );
        emit("dragPassage", event, passage);
    },
);

/**
 * For a column beside the pages (the editor's review rail in the PDF layout, ADR 5): where each page
 * starts in the scroller's content (`tops`), the zoom, the scroller itself, and a reveal of a spot in
 * that content (px), with the same care as a mark's (not while the reader scrolls; `key` once).
 */
const geometry: PdfViewerGeometry = {
    tops: pages.tops,
    scale: pdf.scale,
    scroller: scrollRoot,
    ready,
    reveal(key, top, bottom) {
        reveal.request({ key: `rail:${key}`, locate: () => ({ top, bottom }) }, ready.value);
    },
};

defineExpose({ goPage, currentPage, totalPages, scale: pdf.scale, geometry });
</script>

<template>
    <div ref="rootEl" class="flex h-full min-w-0 flex-col">
        <PdfToolbar
            v-if="url"
            :current-page="currentPage"
            :total-pages="totalPages"
            :zoom-pct="zoomPct"
            :search-open="searchOpen"
            :download-url="url"
            :download-name="filename"
            @go-page="goPage"
            @zoom-in="zoomIn"
            @zoom-out="zoomOut"
            @fit-width="fitWidthAtCentre"
            @toggle-search="toggleSearch"
        >
            <template #status><slot name="toolbar-status" /></template>
            <template #actions><slot name="toolbar-actions" /></template>
        </PdfToolbar>

        <PdfSearchBar
            v-if="searchOpen"
            ref="searchBar"
            v-model="pdf.query.value"
            :count="pdf.matchCount.value"
            :current="pdf.matchCount.value ? pdf.activeIndex.value + 1 : 0"
            :no-text-layer="pdf.hasTextLayer.value === false"
            :indexing="!!pdf.doc.value && !pdf.textReady.value"
            @next="pdf.nextMatch()"
            @prev="pdf.prevMatch()"
            @close="closeSearch"
        />

        <!-- The scroller exists in every state; loading and error are drawn
             over it, so the box that scrolls never appears together with the
             pages (and with it a scrollbar that comes and goes). Pages stay
             white in dark mode, on a muted desk. -->
        <div ref="stageEl" class="relative min-h-0 flex-1 bg-muted/40" :style="framed ? { paddingBottom: `${PAGE_GAP}px` } : undefined" :data-pdf-framed="framed || undefined">
            <div ref="viewportHost" class="group/scroll h-full w-full">
                <div ref="scrollRoot" class="scrollbar-none h-full w-full overflow-auto" :class="opening && 'invisible'" :data-pdf-opening="opening || undefined">
                    <div
                        ref="pageColumn"
                        class="flex min-w-fit flex-col items-center"
                        :style="{ padding: `${COLUMN_PAD}px`, gap: `${PAGE_GAP}px` }"
                    >
                        <template v-if="pdf.doc.value && pdf.baseSize.value">
                            <template v-for="n in pdf.numPages.value" :key="`${url}-${n}`">
                                <PdfPage
                                    v-if="pages.mounted(n)"
                                    :doc="pdf.doc.value"
                                    :page-number="n"
                                    :base="pdf.sizeOf(n)"
                                    :scale="pdf.scale.value"
                                    :query="pdf.query.value"
                                    :focus="shownFocus && shownFocus.page === n ? shownFocus : null"
                                    :active-local="activeLocalFor(n)"
                                    :mark="markOn(n)"
                                    :items="itemsOn(n)"
                                    :root="scrollRoot"
                                    @size="(size) => pdf.notePageSize(n, size)"
                                    @item-hover="(key) => emit('itemHover', key)"
                                    @item-click="(key) => emit('itemClick', key)"
                                    @link="followLink"
                                    @link-hover="(l, box) => emit('linkHover', l?.target ?? null, box)"
                                />
                                <!-- A page outside the window: its box only (same size, same look). -->
                                <div
                                    v-else
                                    class="pdf-page mx-auto bg-white shadow-sm"
                                    :style="{ width: `${pages.box(n).w}px`, height: `${pages.box(n).h}px` }"
                                    :data-page="n"
                                    data-page-placeholder
                                />
                            </template>
                        </template>
                    </div>
                </div>
                <ScrollThumb :target="scrollRoot" :content="pageColumn" />
            </div>

            <Transition name="motion-anchored">
                <SelectionPopover
                    v-if="selection"
                    ref="popover"
                    :x="popoverPos.x"
                    :y="popoverPos.y"
                    :side="popoverPos.side"
                    :can-add="false"
                    @add="addSelectionToChat"
                    @copy="copySelection"
                >
                    <slot name="selection-actions" :selection="currentSelection" :close="dropSelection" />
                </SelectionPopover>
            </Transition>

            <p
                v-if="pdf.loading.value"
                class="absolute inset-0 flex items-center justify-center gap-2 text-sm text-muted-foreground"
            >
                <LoaderCircle class="size-4 animate-spin" />
                {{
                    pdf.progress.value === null
                        ? t("pdf.loading")
                        : t("pdf.loadingShare", { pct: Math.round(pdf.progress.value * 100) })
                }}
            </p>
            <div
                v-else-if="pdf.error.value"
                class="absolute inset-0 flex flex-col items-center justify-center gap-2 p-6 text-center text-sm text-muted-foreground"
            >
                <FileX class="size-6 text-muted-foreground/50" />
                <p>{{ t(`pdf.errors.${pdf.error.value}`) }}</p>
                <Button variant="outline" size="sm" @click="pdf.reload()">
                    {{ t("pdf.errors.retry") }}
                </Button>
            </div>
        </div>
    </div>
</template>
