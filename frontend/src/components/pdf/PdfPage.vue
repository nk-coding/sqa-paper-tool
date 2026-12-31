<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref, shallowRef, watch } from "vue";
import {
    loadedPdfjs,
    type PageViewport,
    type PDFDocumentProxy,
    type PDFPageProxy,
    type RenderTask,
    type TextLayer,
} from "./pdfjs";
import { scrollIntoContainer } from "@/lib/utils";
import { locateQuote } from "./evidence";
import { paintMark } from "./markPainter";
import { markAt, type MarkHit, type PageItemMark } from "./mark";
import type { Box } from "./passageMatch";
import type { LooseMatch } from "./looseMatch";
import { pageBox } from "./pageWindow";
import { findMatches, joinTextItems, matchItemRanges } from "./pdfSearch";
import { useTextLayerSelecting } from "./textLayerEnd";
import type { PageSize } from "./usePdfDocument";
import PdfLinkLayer from "./PdfLinkLayer.vue";
import type { LinkTarget, PdfLink } from "./pdfLinks";

const props = defineProps<{
    doc: PDFDocumentProxy;
    pageNumber: number;
    scale: number;
    /** The page's box at scale 1 as the viewer knows it (its own once seen, else
     *  page 1's), for the moment before this page's proxy has arrived. Guessing A4 here instead meant every page
     *  in the document changed size once, early, and all at slightly different
     *  moments: the column reflowed page by page and the scrollbar came and
     *  went with it. A document whose pages differ still settles — it settles
     *  from something close rather than from a guess. */
    base: PageSize;
    /** Current in-document search query (empty → no highlights). */
    query: string;
    /** A citation focused on THIS page (pdf store `focus`), or null. The quote
     *  is painted as `.pdf-evidence` where it stands on the page; where it does
     *  not, its `matches` terms are painted as `.pdf-cite`; where neither is
     *  found the page was only jumped to. Brought into view once per `nonce`. */
    focus: { quote?: string; terms: string[]; rects?: number[][]; nonce: number } | null;
    /** Index of the active hit on this page, or -1 if none active here. */
    activeLocal: number;
    /** A source passage marked on THIS page (`.pdf-mark`, toned by `tone`), or null: its SyncTeX
     *  boxes (`rects`, PDF points) and its text runs (`segments`, see passageMatch); `exact`: the
     *  rects are the passage itself (lib/positions), painted without word matching. The viewer
     *  scrolls to it; the page only paints it. */
    mark?: { rects: number[][]; tone: string; segments: readonly string[]; exact?: boolean; rings?: string } | null;
    /** Review items marked faintly on THIS page (`.pdf-mark-item`, the rail beside the PDF): hovering
     *  one emits `itemHover`, clicking it (without selecting text) `itemClick`. Under the `mark`. */
    items?: readonly PageItemMark[];
    /** Scroll viewport used as the IntersectionObserver root (lazy render). */
    root: HTMLElement | null;
}>();

/** The page's own box at scale 1, once its proxy is here: the viewer keeps it for the box that
 *  stands in for the page while it is not mounted (pageWindow.ts). */
const emit = defineEmits<{
    size: [size: PageSize];
    itemHover: [key: string | null, box: DOMRect | null];
    itemClick: [key: string];
    /** A link into the document was clicked (PdfLinkLayer). */
    link: [target: LinkTarget];
    /** The link under the pointer and its box on screen, or null. */
    linkHover: [link: PdfLink | null, box: DOMRect | null];
}>();

const rootEl = ref<HTMLElement | null>(null);
const canvasEl = ref<HTMLCanvasElement | null>(null);
const textLayerEl = ref<HTMLElement | null>(null);
const textLayerEnd = useTextLayerSelecting(textLayerEl);
const highlightEl = ref<HTMLElement | null>(null);

const page = shallowRef<PDFPageProxy | null>(null);
const rendered = ref(false);
const visible = ref(false);

// The scale the canvas bitmap and text layer were actually rasterised at (0 =
// nothing rendered yet). `props.scale` is the *target* the user is zooming to;
// the two diverge during a zoom gesture and reconverge once it settles.
const renderScale = ref(0);
// Viewport at `renderScale` — drives the intrinsic (pre-transform) size of the
// canvas/text-layer wrapper.
const renderViewport = shallowRef<PageViewport | null>(null);

// Cheap page geometry at the *target* scale (pure math, no raster) — sizes the
// outer page box so neighbours reflow to the target zoom immediately.
const displayViewport = computed<PageViewport | null>(() =>
    page.value ? page.value.getViewport({ scale: props.scale }) : null,
);

/** The box this page occupies in the column: its own once known, the
 *  document's until then. Never absent, so the column's height is right from
 *  the first frame and the scroll geometry does not move under the reader. */
const box = computed(() => {
    const vp = displayViewport.value;
    return vp ? { w: Math.floor(vp.width), h: Math.floor(vp.height) } : pageBox(props.base, props.scale);
});

// Bridge factor: how much to CSS-scale the already-rendered bitmap so it fills
// the target box while a crisp re-raster is still pending. Exactly 1 when
// settled — the common, transform-free case.
const bridgeScale = computed(() => (renderScale.value ? props.scale / renderScale.value : 1));

// The raster scale the highlight boxes were painted at (0 = none painted). A new raster lands
// before its text layer (async), and only then are the marks repainted: until that, the layer
// scales its old boxes onto the new raster, so the marks never lag behind the page during a zoom.
const paintedScale = ref(0);
const markScale = computed(() => (paintedScale.value && renderScale.value ? renderScale.value / paintedScale.value : 1));

// Text layer output kept for the search painter: item strings (for matching) and
// the aligned DOM spans (for geometry). Rebuilt on every (re)render.
let textInfo: { text: string; starts: number[]; divs: HTMLElement[] } | null = null;
let renderTask: RenderTask | null = null;
let textLayer: TextLayer | null = null;
let observer: IntersectionObserver | null = null;

// Re-raster is throttled, not per-frame: a continuous zoom (Ctrl+wheel / pinch
// fires dozens of scale changes a second) re-rasters on a fixed cadence while the
// CSS `bridgeScale` transform carries the frames in between. So the page keeps
// sharpening "from time to time" as you zoom rather than blurring until you stop,
// yet costs a handful of rasters a second instead of 60. A trailing tick always
// lands on the final resting scale, so it ends crisp.
const RENDER_INTERVAL = 150;
let renderTimer: number | null = null;
let lastRenderAt = 0;

function clearRenderTimer() {
    if (renderTimer !== null) {
        clearTimeout(renderTimer);
        renderTimer = null;
    }
}

/**
 * Ask for a raster at the current target scale. `immediate` (first appearance,
 * or nothing rendered yet) renders now; during a zoom the raster is throttled to
 * one per {@link RENDER_INTERVAL}, and `renderPage` reads the *live* scale when it
 * fires, so the pending tick always captures wherever the zoom has reached.
 */
function scheduleRender(immediate = false) {
    if (!visible.value || !page.value) return;
    if (immediate || renderScale.value === 0) {
        clearRenderTimer();
        lastRenderAt = Date.now();
        void renderPage();
        return;
    }
    if (renderTimer !== null) return; // one already queued within this interval
    const wait = Math.max(0, RENDER_INTERVAL - (Date.now() - lastRenderAt));
    renderTimer = window.setTimeout(() => {
        renderTimer = null;
        lastRenderAt = Date.now();
        void renderPage();
    }, wait);
}

async function renderPage() {
    const p = page.value;
    const canvas = canvasEl.value;
    const textDiv = textLayerEl.value;
    if (!p || !canvas || !textDiv) return;

    const scaleAtRender = props.scale;
    const vp = p.getViewport({ scale: scaleAtRender });

    cancelRender();

    const dpr = window.devicePixelRatio || 1;
    const cw = Math.floor(vp.width * dpr);
    const ch = Math.floor(vp.height * dpr);

    // Raster into a detached buffer, then blit in one synchronous step. The
    // visible canvas is never cleared to blank between zoom settles (which
    // resizing `canvas.width` would do), so there is no flash — the equivalent
    // of pdf.js keeping the previous canvas on screen until the new one is ready.
    const buffer = document.createElement("canvas");
    buffer.width = cw;
    buffer.height = ch;
    const task = p.render({
        canvas: buffer,
        viewport: vp,
        transform: dpr !== 1 ? [dpr, 0, 0, dpr, 0, 0] : undefined,
    });
    renderTask = task;
    try {
        await task.promise;
    } catch {
        return; // cancelled (re-render / unmount) — a newer render owns the page
    }
    if (renderTask !== task) return;

    canvas.width = cw;
    canvas.height = ch;
    canvas.style.width = `${Math.floor(vp.width)}px`;
    canvas.style.height = `${Math.floor(vp.height)}px`;
    canvas.getContext("2d")?.drawImage(buffer, 0, 0);

    // Publish the new raster geometry — `bridgeScale` snaps back to 1, dropping
    // the transient CSS transform now that the bitmap is crisp at the target.
    renderViewport.value = vp;
    renderScale.value = scaleAtRender;

    // Text layer for selection + search geometry. Positioned over the canvas.
    textDiv.replaceChildren();
    textDiv.style.setProperty("--total-scale-factor", String(scaleAtRender));
    textDiv.style.width = `${Math.floor(vp.width)}px`;
    textDiv.style.height = `${Math.floor(vp.height)}px`;
    const tl = new (loadedPdfjs().TextLayer)({ textContentSource: p.streamTextContent(), container: textDiv, viewport: vp });
    textLayer = tl;
    try {
        await tl.render();
    } catch {
        return; // cancelled (zoom re-render, released, unmounted): AbortException
    }
    if (textLayer !== tl) return;
    textLayerEnd.appendEnd();

    const itemsStr = tl.textContentItemsStr;
    textInfo = { ...joinTextItems(itemsStr), divs: tl.textDivs };
    rendered.value = true;
    paintHighlights();
}

function cancelRender() {
    renderTask?.cancel();
    renderTask = null;
    textLayer?.cancel();
    textLayer = null;
}

/**
 * Rebuild the highlight overlay from the rendered text-layer geometry. Four kinds,
 * painted into one layer for a consistent look:
 * - review items listed beside the PDF (`props.items`) — faint, lowest;
 * - a source passage (`props.mark`, SyncTeX boxes) — tinted like its margin card, over those;
 * - citation marks (`props.focus`) — persistent yellow, underneath;
 * - in-document search hits (`props.query`) — amber, the active one emphasised,
 *   painted on top and scrolled into view.
 *
 * The typed query is matched literally: the user sees a hit count and must be
 * able to trust it. Citation terms and quoted passages come from elsewhere and
 * were never typed against this text layer, so they are matched loosely — the
 * layer glues its items together without spaces and hyphenates across lines,
 * which no exact needle survives (see lib/looseMatch).
 */
/** The focus nonce the page last scrolled to, so a repaint does not scroll again. */
let scrolledFor = 0;
/** The active search hit changed and has not been brought into view yet. */
let hitScrollPending = false;

/** A rect in PDF points (top-left origin) as a box in the rendered page's pixels, or null before rendering. */
function cssBox([x0, y0, x1, y1]: number[]): Box | null {
    const p = page.value;
    const vp = renderViewport.value;
    if (!p || !vp) return null;
    const [vx0, , , vy1] = p.view as [number, number, number, number];
    const [a, b, c, d, e, f] = vp.transform as number[];
    const tx = (x: number, y: number) => [a * x + c * y + e, b * x + d * y + f];
    const [ax, ay] = tx(x0 + vx0, vy1 - y1);
    const [bx, by] = tx(x1 + vx0, vy1 - y0);
    return { left: Math.min(ax, bx), top: Math.min(ay, by), right: Math.max(ax, bx), bottom: Math.max(ay, by) };
}

function paintHighlights() {
    const layer = highlightEl.value;
    const container = rootEl.value;
    if (!layer || !container) return;
    layer.replaceChildren();
    paintedScale.value = renderScale.value;
    if (!textInfo) return;

    const base = container.getBoundingClientRect();
    // The highlight layer lives inside the wrapper, so if a bridge transform is
    // active (repaint mid-zoom) client rects come back scaled — divide back into
    // the wrapper's own coordinate space, where the boxes are placed.
    const s = bridgeScale.value || 1;

    /** Paint every match of `needle`; `activeLocal` (search only) emphasises one. */
    function paint(needle: string, cls: string, activeLocal: number) {
        const q = needle.trim();
        if (!q) return;
        paintRanges(findMatches(textInfo!.text, q), cls, activeLocal);
    }

    /** Paint character ranges of the page text; returns the first box drawn. */
    function paintRanges(matches: LooseMatch[], cls: string, activeLocal: number): HTMLElement | null {
        let first: HTMLElement | null = null;
        matches.forEach((match, local) => {
            const active = local === activeLocal;
            let firstRect: HTMLElement | null = null;
            for (const part of matchItemRanges(match, textInfo!.starts)) {
                const node = textInfo!.divs[part.itemIndex]?.firstChild;
                if (!node || node.nodeType !== Node.TEXT_NODE) continue;
                const range = document.createRange();
                const len = node.textContent?.length ?? 0;
                range.setStart(node, Math.min(part.from, len));
                range.setEnd(node, Math.min(part.to, len));
                for (const r of range.getClientRects()) {
                    const box = document.createElement("div");
                    box.className = active ? `${cls} pdf-hit-active` : cls;
                    box.style.left = `${(r.left - base.left) / s}px`;
                    box.style.top = `${(r.top - base.top) / s}px`;
                    box.style.width = `${r.width / s}px`;
                    box.style.height = `${r.height / s}px`;
                    layer!.appendChild(box);
                    firstRect ??= box;
                }
            }
            // Once per navigation (next/previous, a new query), not on every
            // repaint: a zoom, or the page being rendered again after it was
            // scrolled away and released, must not pull the reader back.
            if (active && firstRect && hitScrollPending) {
                hitScrollPending = false;
                scrollIntoContainer(firstRect, { block: "center", behavior: "smooth", container: props.root });
            }
            first ??= firstRect;
        });
        return first;
    }

    /** Paint item locator rects (PDF points, top-left origin) as evidence boxes. */
    function paintRects(rects: number[][]): HTMLElement | null {
        let first: HTMLElement | null = null;
        for (const r of rects) {
            const b = cssBox(r);
            if (!b) continue;
            const box = document.createElement("div");
            box.className = "pdf-cite pdf-evidence";
            box.style.left = `${b.left}px`;
            box.style.top = `${b.top}px`;
            box.style.width = `${b.right - b.left}px`;
            box.style.height = `${b.bottom - b.top}px`;
            layer!.appendChild(box);
            first ??= box;
        }
        return first;
    }

    const pad = 1.5 * (renderScale.value || props.scale);
    const regionOf = (rects: number[][]) => rects.map(cssBox).filter((b): b is Box => !!b);
    itemHits = [];
    for (const it of props.items ?? []) {
        const look = it.look ? ` pdf-mark-coverage${it.look === "statement" ? " pdf-mark-statement" : ""}` : "";
        const ringed = it.key === props.mark?.rings ? " pdf-mark-ringed" : "";
        const cls = `pdf-mark pdf-mark-item pdf-mark-${it.tone}${look}${ringed}`;
        const boxes = paintMark({ layer, base, scale: s, info: textInfo, region: regionOf(it.rects), segments: it.segments, exact: it.exact, cls, pad, key: it.key, color: it.color });
        for (const box of boxes) itemHits.push({ key: it.key, box });
    }
    showHovered();
    const m = props.mark;
    if (m?.rects.length) {
        paintMark({ layer, base, scale: s, info: textInfo, region: regionOf(m.rects), segments: m.segments, exact: m.exact, cls: `pdf-mark pdf-mark-${m.tone}`, pad });
    }
    const f = props.focus;
    if (f && f.rects?.length) {
        const first = paintRects(f.rects);
        if (first && f.nonce !== scrolledFor) {
            scrolledFor = f.nonce;
            scrollIntoContainer(first, { block: "center", behavior: "smooth", container: props.root });
        }
    } else if (f) {
        const hits = locateQuote(textInfo.text, f.quote, f.terms);
        if (hits.ranges.length) {
            const cls = hits.kind === "quote" ? "pdf-cite pdf-evidence" : "pdf-cite";
            const first = paintRanges(hits.ranges, cls, -1);
            // Once per click, not on every repaint (a zoom repaints, and must
            // not yank the page back) — a second click on the same pill has
            // a new nonce and scrolls again.
            if (first && f.nonce !== scrolledFor) {
                scrolledFor = f.nonce;
                scrollIntoContainer(first, { block: "center", behavior: "smooth", container: props.root });
            }
        }
    }
    paint(props.query, "pdf-hit", props.activeLocal);
}

// ---- Item marks under the pointer (props.items) ------------------------------
/** The painted boxes of the item marks (layer pixels), and the item under the pointer. */
let itemHits: MarkHit[] = [];
const hoveredKey = ref<string | null>(null);

/** The item mark under a pointer event and its box on screen, or null. The highlight layer takes no pointer events (text stays selectable). */
function itemAt(e: MouseEvent): { key: string; box: DOMRect } | null {
    const root = rootEl.value;
    if (!itemHits.length || !root) return null;
    const base = root.getBoundingClientRect();
    const s = (bridgeScale.value || 1) * markScale.value;
    const hit = markAt(itemHits, (e.clientX - base.left) / s, (e.clientY - base.top) / s);
    if (!hit) return null;
    const b = hit.box;
    return { key: hit.key, box: new DOMRect(base.left + b.left * s, base.top + b.top * s, (b.right - b.left) * s, (b.bottom - b.top) * s) };
}

/** The hovered item's boxes carry `data-hovered` (a stronger tint). */
function showHovered() {
    for (const el of highlightEl.value?.querySelectorAll<HTMLElement>(".pdf-mark-item") ?? []) {
        el.toggleAttribute("data-hovered", el.dataset.markKey === hoveredKey.value);
    }
}

function setHovered(hit: { key: string; box: DOMRect } | null) {
    const key = hit?.key ?? null;
    if (key === hoveredKey.value) return;
    hoveredKey.value = key;
    showHovered();
    emit("itemHover", key, hit?.box ?? null);
}

function onPointerMove(e: PointerEvent) {
    // While text is being selected the marks stay as they are.
    if (e.buttons) return;
    setHovered(itemAt(e));
}

function onClick(e: MouseEvent) {
    const key = itemAt(e)?.key;
    const sel = window.getSelection();
    if (key && (!sel || sel.isCollapsed)) emit("itemClick", key);
}

function setupObserver() {
    observer?.disconnect();
    if (!rootEl.value) return;
    // `root` may still be null on first mount (the parent resolves the scroll
    // viewport after children mount) — re-run when it arrives.
    observer = new IntersectionObserver(
        (entries) => {
            visible.value = entries[0]?.isIntersecting ?? false;
        },
        { root: props.root, rootMargin: "150% 0px" },
    );
    observer.observe(rootEl.value);
}

watch(() => props.root, setupObserver);

let disposed = false;

onMounted(async () => {
    let p: PDFPageProxy;
    try {
        p = await props.doc.getPage(props.pageNumber);
    } catch {
        return; // document torn down (replaced / project switched) meanwhile
    }
    // Unmounted while the proxy was on its way: no observer for a dead page.
    if (disposed) {
        p.cleanup();
        return;
    }
    page.value = p;
    const own = p.getViewport({ scale: 1 });
    emit("size", { width: own.width, height: own.height });
    setupObserver();
});

onBeforeUnmount(() => {
    disposed = true;
    observer?.disconnect();
    observer = null;
    if (hoveredKey.value) emit("itemHover", null, null);
    clearRenderTimer();
    cancelRender();
    page.value?.cleanup();
});

/**
 * Give the raster back once the page is far out of view (beyond the
 * observer's margin). A 300-page thesis read to the end would otherwise keep
 * 300 page bitmaps — at device pixel ratio 2 several MB each — alive.
 */
function release() {
    clearRenderTimer();
    cancelRender();
    if (!renderScale.value && !rendered.value) return;
    const canvas = canvasEl.value;
    if (canvas) {
        canvas.width = 0;
        canvas.height = 0;
        canvas.style.width = "";
        canvas.style.height = "";
    }
    textLayerEl.value?.replaceChildren();
    highlightEl.value?.replaceChildren();
    paintedScale.value = 0;
    itemHits = [];
    textInfo = null;
    rendered.value = false;
    renderScale.value = 0;
    renderViewport.value = null;
}

watch(visible, (v) => {
    if (!v) release();
});

// First appearance (scrolled into range): raster immediately at the current scale.
watch([visible, page], () => scheduleRender(true));

// Zoom: raster is debounced — the CSS bridge transform carries the intervening
// frames, so we don't re-raster every wheel/pinch tick.
watch(() => props.scale, () => scheduleRender());

watch([() => props.query, () => props.activeLocal], () => {
    hitScrollPending = true;
});

// Repaint highlights when the query, the active hit, the focus or the mark change.
watch([() => props.query, () => props.activeLocal, () => props.focus?.nonce ?? 0, () => props.mark, () => props.items], () => {
    if (rendered.value) paintHighlights();
});
</script>

<template>
    <div
        ref="rootEl"
        class="pdf-page relative mx-auto overflow-hidden bg-white shadow-sm"
        :class="hoveredKey && 'pdf-page-on-item'"
        :style="{
            width: `${box.w}px`,
            height: `${box.h}px`,
            // Let the browser skip layout/paint of off-screen pages: on a long
            // document a zoom would otherwise reflow every page's box each tick.
            // The explicit height above keeps scroll geometry correct while skipped.
            contentVisibility: 'auto',
            containIntrinsicSize: `${box.w}px ${box.h}px`,
        }"
        :data-page="pageNumber"
        @pointermove="onPointerMove"
        @pointerleave="setHovered(null)"
        @click="onClick"
    >
        <!-- Bitmap + text layer live at `renderScale`; the wrapper is CSS-scaled
             by `bridgeScale` (1 when settled) to bridge to the target zoom
             without a re-raster. -->
        <div
            class="absolute left-0 top-0 origin-top-left"
            :style="{
                width: renderViewport ? `${Math.floor(renderViewport.width)}px` : undefined,
                height: renderViewport ? `${Math.floor(renderViewport.height)}px` : undefined,
                transform: bridgeScale === 1 ? undefined : `scale(${bridgeScale})`,
            }"
        >
            <canvas ref="canvasEl" class="block" />
            <div ref="textLayerEl" class="pdf-text-layer" />
            <div
                ref="highlightEl"
                class="pointer-events-none absolute inset-0 origin-top-left"
                :style="{ transform: markScale === 1 ? undefined : `scale(${markScale})` }"
            />
        </div>
        <PdfLinkLayer :page="page" @follow="(t) => emit('link', t)" @hover="(l, b) => emit('linkHover', l, b)" />
    </div>
</template>

<!-- Unscoped: pdf.js creates the text-layer spans imperatively, so scoped
     styles (which key off compile-time data attributes) would never match them.
     Rules are namespaced under .pdf-text-layer / .pdf-hit to avoid collisions.
     Minimal port of pdf.js's text-layer CSS (the full pdf_viewer.css pulls in
     editor-only image assets we don't ship). -->
<style>
.pdf-text-layer {
    position: absolute;
    inset: 0;
    overflow: clip;
    opacity: 1;
    line-height: 1;
    text-size-adjust: none;
    forced-color-adjust: none;
    transform-origin: 0 0;
    z-index: 1;
    --min-font-size: 1;
    --text-scale-factor: calc(var(--total-scale-factor) * var(--min-font-size));
    --min-font-size-inv: calc(1 / var(--min-font-size));
}
.pdf-text-layer :is(span, br) {
    color: transparent;
    position: absolute;
    white-space: pre;
    cursor: text;
    transform-origin: 0% 0%;
}
.pdf-text-layer > :not(.markedContent) {
    z-index: 1;
    --font-height: 0;
    font-size: calc(var(--text-scale-factor) * var(--font-height));
    --scale-x: 1;
    --rotate: 0deg;
    transform: rotate(var(--rotate)) scaleX(var(--scale-x)) scale(var(--min-font-size-inv));
}
.pdf-text-layer > .endOfContent {
    display: block;
    position: absolute;
    inset: 100% 0 0;
    z-index: 0;
    transform: none;
    cursor: default;
    user-select: none;
}
.pdf-text-layer.selecting > .endOfContent {
    top: 0;
}
.pdf-text-layer ::selection {
    background: var(--paper-selection);
}
.pdf-cite {
    position: absolute;
    /* yellow-400 — a highlighter over the cited passage. */
    background: rgb(250 204 21 / 0.4);
    border-radius: 2px;
    z-index: 2;
}
/* The sentence a claim rests on: the same highlighter, a shade stronger and
   underlined, so it reads as THE passage and not as one more matched word. */
.pdf-evidence {
    background: rgb(250 204 21 / 0.55);
    box-shadow: inset 0 -2px 0 rgb(202 138 4 / 0.9);
}
/* A source passage of the manuscript (review margin, Verify mode), tinted like its margin card:
   comments amber, claims blue, suggestions green. Under the other marks. */
.pdf-mark {
    position: absolute;
    --pdf-mark-tone: var(--accent-amber);
    /* Like the item's highlight in the editor when it is selected (annotations/editor/theme.ts). */
    background: color-mix(in oklch, var(--pdf-mark-tone) 26%, transparent);
    box-shadow: inset 0 -1px 0 color-mix(in oklch, var(--pdf-mark-tone) 55%, transparent);
    border-radius: 3px;
    z-index: 1;
}
.pdf-mark-claim {
    --pdf-mark-tone: var(--accent-blue);
}
/* Every item listed in the review rail beside the PDF: faint, like its highlight in the editor, and
   a shade stronger under the pointer. Pointing at one makes the text there a link to its card. */
.pdf-mark-item {
    background: color-mix(in oklch, var(--pdf-mark-tone) 12%, transparent);
    box-shadow: inset 0 -1px 0 color-mix(in oklch, var(--pdf-mark-tone) 40%, transparent);
}
.pdf-mark-item[data-hovered] {
    background: color-mix(in oklch, var(--pdf-mark-tone) 22%, transparent);
}
/* Verify's PDF with every claim marked (ADR 9): every listed claim in its state's colour, readable at a glance;
   an unsupported sentence with a dashed underline. */
.pdf-mark-item.pdf-mark-coverage {
    background: color-mix(in oklch, var(--pdf-mark-tone) 20%, transparent);
    box-shadow: inset 0 -2px 0 color-mix(in oklch, var(--pdf-mark-tone) 70%, transparent);
}
.pdf-mark-item.pdf-mark-coverage[data-hovered] {
    background: color-mix(in oklch, var(--pdf-mark-tone) 32%, transparent);
}
.pdf-mark-item.pdf-mark-statement {
    box-shadow: none;
    border-bottom: 2px dashed color-mix(in oklch, var(--pdf-mark-tone) 80%, transparent);
}
.pdf-page-on-item .pdf-text-layer span {
    cursor: pointer;
}
/* The selected item in Verify's PDF with every claim marked: a ring, so its own state colour stays visible. */
.pdf-mark-current {
    background: transparent;
    box-shadow: 0 0 0 2px color-mix(in oklch, var(--foreground) 75%, transparent);
    z-index: 2;
}
/* The item under that ring keeps its fill but not its underline (or dashed line): the ring says it. */
.pdf-mark-item.pdf-mark-ringed {
    box-shadow: none;
    border-bottom: none;
}
.pdf-mark-suggestion {
    --pdf-mark-tone: var(--house-in);
}
.pdf-hit {
    position: absolute;
    background: rgb(56 189 248 / 0.4); /* sky-400 — in-document search hits */
    border-radius: 2px;
    z-index: 3;
}
.pdf-hit-active {
    background: rgb(14 165 233 / 0.55); /* sky-500 — the current hit */
    outline: 1px solid rgb(2 132 199);
}
</style>

<!-- Addition to the verbatim block above, from pdf.js's own text-layer CSS:
     line breaks must not paint a selection box at the page's left edge. -->
<style>
.pdf-text-layer br::selection {
    background: transparent;
}
</style>
