import { computed, onScopeDispose, ref, shallowRef, toValue, watch, type MaybeRefOrGetter } from "vue";
import { ImageDecoderFactory } from "./imageDecoders";
import { loadPdfjs, type PDFDocumentProxy } from "./pdfjs";
import { findMatches, joinTextItems } from "./pdfSearch";
import { watchStall } from "./stall";

/** A page's box at scale 1 — the document's own geometry. */
export interface PageSize {
    width: number;
    height: number;
}

/** A single in-document search hit, located to a page and its order on it. */
export interface FlatMatch {
    /** 1-based page number. */
    page: number;
    /** Index of this hit among the page's hits (0-based). */
    local: number;
}

export type LoadError = "notfound" | "auth" | "stalled" | "generic";

const MIN_SCALE = 0.4;
const MAX_SCALE = 4;
const SCALE_STEP = 1.2;
/** Pages whose text is extracted at the same time (search index). */
const EXTRACT_PARALLEL = 6;

/** Sizes of the pages at scale 1 as they become known (`base` until then), with a change counter. */
function usePageSizes(base: () => PageSize | null) {
    let sizes: (PageSize | undefined)[] = [];
    const version = ref(0);
    /** Page `n`'s box at scale 1: its own once a proxy of it was seen, the document's (page 1's) until then. */
    function sizeOf(n: number): PageSize {
        void version.value;
        return sizes[n - 1] ?? base() ?? { width: 0, height: 0 };
    }
    /** Record a page's own box (from its proxy); only a size that differs relayouts the column. */
    function note(n: number, size: PageSize) {
        const known = sizes[n - 1] ?? base();
        sizes[n - 1] = size;
        if (!known || known.width !== size.width || known.height !== size.height) version.value++;
    }
    function reset() {
        sizes = [];
        version.value++;
    }
    return { sizeOf, note, reset, version };
}

/**
 * Loads and owns one PDF via **pdf.js** — our own rendering rather than the
 * browser's built-in viewer, because page jumps, zoom, highlighting and
 * in-document search all need to be ours. Reacts to `url`: changing it reloads.
 *
 * Beyond the document itself it owns:
 * - `hasTextLayer` — whether the document's extracted text has anything in it
 *   (a scan without OCR has none, so search/highlighting cannot find anything).
 * - the in-document search index: per-page match counts and a flat, ordered hit
 *   list driving the counter and next/previous navigation.
 * - `scale` (zoom) for the rendered pages.
 * - the page sizes as they become known (`sizeOf`): page 1's box stands in for
 *   the others until their own proxies arrive, so no page is fetched just to
 *   lay the column out.
 *
 * The search index is built only once search is opened (`ensureText`).
 */
export function usePdfDocument(source: {
    /** Where the bytes are (GET /api/projects/{pid}/documents/{kind}/file). */
    url: MaybeRefOrGetter<string | null>;
}) {
    const doc = shallowRef<PDFDocumentProxy | null>(null);
    const numPages = ref(0);
    // Page 1 at scale 1, and known BEFORE `doc` is published — see load().
    const baseSize = shallowRef<PageSize | null>(null);
    const loading = ref(false);
    const error = ref<LoadError | null>(null);
    /** Share of the file arrived while loading, 0..1, or null while the size
     *  is not known yet — so "loading" can say whether anything is arriving. */
    const progress = ref<number | null>(null);

    // Per-page plain text (joined text items), the basis for both the text-layer
    // notice and the search counter. `null` until extraction finishes.
    const pageTexts = shallowRef<string[] | null>(null);
    const hasTextLayer = ref<boolean | null>(null);

    const scale = ref(1);
    const sizes = usePageSizes(() => baseSize.value);
    /** The load whose text extraction (search index) has been started; 0 = none. */
    let textFor = 0;

    // In-document search query. Declared here (not in the search section below)
    // because the initial `immediate` load watch resets it during setup.
    const query = ref("");

    // Bumped on every (re)load so stale async results (doc load, metadata, text
    // extraction) can detect they were superseded and bail out.
    let loadSeq = 0;
    // The loading task owns teardown in pdf.js v6 (PDFDocumentProxy has no
    // `destroy`); destroying it also tears down the document and worker port.
    let loadingTask: ReturnType<Awaited<ReturnType<typeof loadPdfjs>>["getDocument"]> | null = null;

    async function destroyDoc() {
        const task = loadingTask;
        loadingTask = null;
        doc.value = null;
        if (task) await task.destroy().catch(() => {});
    }

    async function extractText(d: PDFDocumentProxy, seq: number) {
        const texts: string[] = new Array(d.numPages).fill("");
        // A few pages in flight at once: one at a time is a worker round trip
        // per page, and a 300-page thesis took ~25 s to become searchable.
        let next = 1;
        async function worker() {
            while (next <= d.numPages) {
                const p = next++;
                if (seq !== loadSeq) return;
                const strs: string[] = [];
                try {
                    const page = await d.getPage(p);
                    if (seq !== loadSeq) return;
                    const box = page.getViewport({ scale: 1 });
                    sizes.note(p, { width: box.width, height: box.height });
                    const content = await page.getTextContent();
                    for (const it of content.items) {
                        // Marked-content markers carry no `str`; only real text items do.
                        if ("str" in it) strs.push(it.str);
                    }
                } catch {
                    // Torn down mid-way (document replaced, panel gone): nothing to report.
                    if (seq !== loadSeq) return;
                    continue;
                }
                texts[p - 1] = joinTextItems(strs).text;
            }
        }
        await Promise.all(Array.from({ length: Math.min(EXTRACT_PARALLEL, d.numPages) }, worker));
        if (seq !== loadSeq) return;
        pageTexts.value = texts;
        hasTextLayer.value = texts.some((t) => t.trim().length > 0);
    }

    /**
     * Load `url`. `attempt` counts the tries after a stall: a load that goes
     * silent (see ./stall) is torn down and tried ONCE more on its own — the
     * usual cause is a connection that broke mid-body and will not break the
     * same way twice — and after that the reader says so and offers the retry
     * instead of spinning.
     */
    async function load(url: string, attempt = 0) {
        const seq = ++loadSeq;
        loading.value = true;
        error.value = null;
        progress.value = null;
        pageTexts.value = null;
        hasTextLayer.value = null;
        query.value = "";
        scale.value = 1;
        baseSize.value = null;
        sizes.reset();
        await destroyDoc();
        // A newer load started while the old document was torn down: its task
        // is the one to keep — starting ours now would leave one nobody destroys.
        if (seq !== loadSeq) return;
        const { getDocument } = await loadPdfjs();
        if (seq !== loadSeq) return;

        const task = getDocument({ url, BinaryDataFactory: ImageDecoderFactory });
        loadingTask = task;
        const stall = watchStall(() => {
            if (seq !== loadSeq) return;
            if (attempt === 0) {
                void load(url, 1);
                return;
            }
            loadSeq++;
            void destroyDoc();
            numPages.value = 0;
            error.value = "stalled";
            loading.value = false;
        });
        task.onProgress = ({ loaded, total }: { loaded: number; total?: number }) => {
            stall.progress();
            if (seq === loadSeq && total) progress.value = Math.min(1, loaded / total);
        };
        try {
            const loaded = await task.promise;
            stall.progress();
            // Superseded by a newer load — that load's destroyDoc() normally tore
            // this task down already; make sure, it is no longer reachable.
            if (seq !== loadSeq) {
                if (loadingTask !== task) void task.destroy().catch(() => {});
                return;
            }

            // Page 1 before the reader is told it has a document, and that
            // order is the point. Everything that lays the document out is a
            // function of this box: the fit to the column's width, and the
            // space each page reserves before its own proxy arrives. A reader
            // that learns it afterwards lays the document out twice — once at
            // a guessed A4, once for real — and the second pass is what a
            // scrollbar appearing and vanishing again is made of.
            const first = await loaded.getPage(1);
            if (seq !== loadSeq) {
                if (loadingTask !== task) void task.destroy().catch(() => {});
                return;
            }
            const box = first.getViewport({ scale: 1 });
            const size = { width: box.width, height: box.height };
            baseSize.value = size;
            sizes.note(1, size);
            doc.value = loaded;
            numPages.value = loaded.numPages;
            loading.value = false;
        } catch (err: unknown) {
            if (seq !== loadSeq) return;
            error.value = classifyError(err);
            numPages.value = 0;
            loading.value = false;
        } finally {
            stall.stop();
        }
    }

    /**
     * Build the search index (the text of every page) once per document, when search is first
     * opened, not at load: a 400-page PDF would otherwise fetch 400 page proxies and their text
     * while the reader waits for page 1.
     */
    function ensureText() {
        const d = doc.value;
        if (!d || textFor === loadSeq) return;
        textFor = loadSeq;
        void extractText(d, loadSeq);
    }

    /** Try the current file again — the way out of a stalled load. */
    function reload() {
        const url = toValue(source.url);
        if (url) void load(url);
    }

    watch(
        () => toValue(source.url),
        (url) => {
            if (!url) {
                loadSeq++;
                void destroyDoc();
                numPages.value = 0;
                baseSize.value = null;
                pageTexts.value = null;
                hasTextLayer.value = null;
                error.value = null;
                loading.value = false;
                return;
            }
            void load(url);
        },
        { immediate: true },
    );

    // The component is gone: free the document and its worker port. Without
    // this every project switch / panel remount left a parsed PDF behind.
    onScopeDispose(() => {
        loadSeq++;
        void destroyDoc();
    });

    // ---- Zoom -------------------------------------------------------------
    function clampScale(v: number) {
        return Math.min(MAX_SCALE, Math.max(MIN_SCALE, v));
    }
    function zoomIn() {
        scale.value = clampScale(scale.value * SCALE_STEP);
    }
    function zoomOut() {
        scale.value = clampScale(scale.value / SCALE_STEP);
    }
    function setScale(v: number) {
        scale.value = clampScale(v);
    }

    // ---- In-document search ----------------------------------------------
    const matches = computed<FlatMatch[]>(() => {
        const texts = pageTexts.value;
        const q = query.value.trim();
        if (!texts || !q) return [];
        const out: FlatMatch[] = [];
        for (let i = 0; i < texts.length; i++) {
            const count = findMatches(texts[i], q).length;
            for (let local = 0; local < count; local++) out.push({ page: i + 1, local });
        }
        return out;
    });

    const activeIndex = ref(0);
    watch(matches, () => {
        activeIndex.value = 0;
    });

    const matchCount = computed(() => matches.value.length);
    const activeMatch = computed<FlatMatch | null>(() => matches.value[activeIndex.value] ?? null);

    /** page (1-based) → number of hits on it, for the per-page painter. */
    const matchesByPage = computed<Map<number, number>>(() => {
        const map = new Map<number, number>();
        for (const m of matches.value) map.set(m.page, (map.get(m.page) ?? 0) + 1);
        return map;
    });

    function nextMatch() {
        if (!matchCount.value) return;
        activeIndex.value = (activeIndex.value + 1) % matchCount.value;
    }
    function prevMatch() {
        if (!matchCount.value) return;
        activeIndex.value = (activeIndex.value - 1 + matchCount.value) % matchCount.value;
    }

    return {
        doc,
        numPages,
        baseSize,
        loading,
        error,
        progress,
        reload,
        hasTextLayer,
        /** The search index is built (until then "no hits" would be a lie). */
        textReady: computed(() => pageTexts.value !== null),
        ensureText,
        /** A page's box at scale 1 (page 1's until the page's own is known) and recording it. */
        sizeOf: sizes.sizeOf,
        notePageSize: sizes.note,
        scale,
        zoomIn,
        zoomOut,
        setScale,
        // search
        query,
        matches,
        matchCount,
        activeIndex,
        activeMatch,
        matchesByPage,
        nextMatch,
        prevMatch,
    };
}

function classifyError(err: unknown): LoadError {
    const e = err as { name?: string; status?: number };
    if (e?.name === "MissingPDFException" || e?.status === 404) return "notfound";
    if (e?.status === 401 || e?.status === 403) return "auth";
    return "generic";
}
