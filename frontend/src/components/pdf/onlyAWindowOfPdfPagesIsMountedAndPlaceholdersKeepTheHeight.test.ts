import { afterEach, beforeAll, describe, expect, it, vi } from "vitest";
import { defineComponent, h, nextTick } from "vue";
import { TooltipProvider } from "reka-ui";
import { flushPromises, mount, type VueWrapper } from "@vue/test-utils";
import { createPinia, setActivePinia } from "pinia";
import { createI18n } from "vue-i18n";
import { COLUMN_PAD, MOUNT_SCREENS, PAGE_GAP, columnHeight, mountRange, pageAt, pageTops } from "./pageWindow";

const PAGES = 400;
const A4 = { width: 595, height: 842 };
const LANDSCAPE = { width: 842, height: 595 };
/** Page 7 is landscape: its own size arrives with its proxy (mounted) or the search index. */
const sizeOf = (n: number) => (n === 7 ? LANDSCAPE : A4);
const getPage = vi.fn(async (n: number) => ({
    view: [0, 0, sizeOf(n).width, sizeOf(n).height],
    getViewport: ({ scale }: { scale: number }) => ({ width: sizeOf(n).width * scale, height: sizeOf(n).height * scale }),
    getTextContent: async () => ({ items: [] }),
    cleanup: () => undefined,
}));

vi.mock("./pdfjs", () => ({
    loadPdfjs: async () => ({
        getDocument: () => ({ promise: Promise.resolve({ numPages: PAGES, getPage }), destroy: async () => undefined }),
    }),
    loadedPdfjs: () => ({}),
}));

beforeAll(() => {
    class Observer {
        observe() {}
        unobserve() {}
        disconnect() {}
    }
    vi.stubGlobal("IntersectionObserver", Observer);
    vi.stubGlobal("ResizeObserver", Observer);
    vi.stubGlobal("matchMedia", () => ({ matches: false, addEventListener() {}, removeEventListener() {} }));
});

let wrapper: VueWrapper | null = null;
afterEach(() => {
    wrapper?.unmount();
    wrapper = null;
    getPage.mockClear();
});

async function viewer() {
    setActivePinia(createPinia());
    const { default: PdfViewer } = await import("./PdfViewer.vue");
    const Host = defineComponent(() => () => h(TooltipProvider, () => h(PdfViewer, { kind: "doc", url: "/big.pdf", active: true })));
    wrapper = mount(Host, {
        global: { plugins: [createI18n({ legacy: false, locale: "en", missingWarn: false, fallbackWarn: false })] },
        attachTo: document.body,
    });
    for (let i = 0; i < 5; i++) {
        await flushPromises();
        await nextTick();
    }
    return wrapper;
}

const px = (el: Element, prop: "height" | "width") => parseFloat((el as HTMLElement).style[prop]);

describe("a long PDF", () => {
    it("mounts only a window of pages; boxes of the right size stand in for the rest", async () => {
        const w = await viewer();
        const boxes = w.findAll("[data-page]");
        expect(boxes).toHaveLength(PAGES);
        const mounted = w.findAll(".pdf-page:not([data-page-placeholder])");
        expect(mounted.length).toBeGreaterThan(0);
        expect(mounted.length).toBeLessThan(12);
        expect(w.findAll("[data-page-placeholder]")).toHaveLength(PAGES - mounted.length);
        // Only the mounted pages fetched a proxy; the search index is not built at load.
        expect(new Set(getPage.mock.calls.map(([n]) => n))).toEqual(new Set([1, ...mounted.map((m) => Number(m.attributes("data-page")))]));
        // The column is as tall as all pages: every box carries its page's size.
        const total = boxes.reduce((h, b) => h + px(b.element, "height"), 0) + (PAGES - 1) * PAGE_GAP + 2 * COLUMN_PAD;
        expect(total).toBe(columnHeight(pageTops(PAGES, () => A4, 1)));
    });

    it("builds the search index only when search opens, and learns the page sizes from it", async () => {
        const w = await viewer();
        const before = getPage.mock.calls.length;
        await w.find("[data-page]").trigger("pointerdown"); // the keyboard is this viewer's
        document.dispatchEvent(new KeyboardEvent("keydown", { key: "f", ctrlKey: true, bubbles: true }));
        for (let i = 0; i < 10; i++) await flushPromises();
        expect(getPage.mock.calls.length).toBeGreaterThanOrEqual(before + PAGES - 1);
        const seventh = w.find("[data-page='7']").element;
        expect([px(seventh, "width"), px(seventh, "height")]).toEqual([LANDSCAPE.width, LANDSCAPE.height]);
    });
});

describe("the page window", () => {
    const tops = pageTops(PAGES, () => A4, 1);

    it("lays the pages out one below the other with the gap and padding", () => {
        expect(tops[0]).toBe(COLUMN_PAD);
        expect(tops[1]).toBe(COLUMN_PAD + A4.height + PAGE_GAP);
        expect(columnHeight(tops)).toBe(PAGES * A4.height + (PAGES - 1) * PAGE_GAP + 2 * COLUMN_PAD);
    });

    it("finds the page at a position and mounts a few screens around the view", () => {
        expect(pageAt(tops, 0)).toBe(1);
        expect(pageAt(tops, tops[199] + 1)).toBe(200);
        expect(pageAt(tops, 1e9)).toBe(PAGES);
        const view = 900;
        const { from, to } = mountRange(tops, tops[199], view);
        expect(from).toBe(pageAt(tops, tops[199] - MOUNT_SCREENS * view));
        expect(to).toBe(pageAt(tops, tops[199] + view + MOUNT_SCREENS * view));
        expect(to - from + 1).toBeLessThan(10);
    });
});
