/**
 * The gap above page 1 is the gap between pages and at the sides (pageWindow.ts): a document opens
 * with page 1 one gap below the toolbar, a page jump leaves one gap above its page, and a fitted
 * page has one gap at each side. A jump that aligned the page's top edge flush with the toolbar hid
 * the column's padding, so page 1 sat glued to the toolbar with a band above it to scroll into.
 */
import { afterEach, beforeAll, describe, expect, it, vi } from "vitest";
import { defineComponent, h, nextTick } from "vue";
import { TooltipProvider } from "reka-ui";
import { flushPromises, mount, type VueWrapper } from "@vue/test-utils";
import { createPinia, setActivePinia } from "pinia";
import { createI18n } from "vue-i18n";
import PdfToolbar from "./PdfToolbar.vue";
import { COLUMN_PAD, PAGE_GAP, fitWidthScale, pageBox, pageTops } from "./pageWindow";

const PAGES = 5;
const A4 = { width: 595, height: 842 };
const VIEW = { width: 700, height: 900 };

vi.mock("./pdfjs", () => ({
    loadPdfjs: async () => ({
        getDocument: () => ({
            promise: Promise.resolve({
                numPages: PAGES,
                getPage: async () => ({
                    view: [0, 0, A4.width, A4.height],
                    getViewport: ({ scale }: { scale: number }) => ({ width: A4.width * scale, height: A4.height * scale }),
                    getTextContent: async () => ({ items: [] }),
                    cleanup: () => undefined,
                }),
            }),
            destroy: async () => undefined,
        }),
    }),
    loadedPdfjs: () => ({}),
}));

function rect(top: number, height: number, left: number, width: number): DOMRect {
    return { top, height, bottom: top + height, left, width, right: left + width, x: left, y: top } as DOMRect;
}

/** jsdom lays nothing out: the scroller is VIEW at the origin, a page sits at its computed top. */
function layOut(el: HTMLElement): DOMRect {
    const scroller = el.closest<HTMLElement>(".overflow-auto");
    const n = Number(el.dataset.page);
    if (el.classList.contains("overflow-auto")) return rect(0, VIEW.height, 0, VIEW.width);
    if (!n || !scroller) return rect(0, 0, 0, 0);
    const w = parseFloat(el.style.width);
    const top = pageTops(PAGES, () => A4, w / A4.width)[n - 1];
    return rect(top - scroller.scrollTop, parseFloat(el.style.height), (VIEW.width - w) / 2, w);
}

beforeAll(() => {
    class Observer {
        observe() {}
        unobserve() {}
        disconnect() {}
    }
    vi.stubGlobal("IntersectionObserver", Observer);
    vi.stubGlobal("ResizeObserver", Observer);
    vi.stubGlobal("matchMedia", () => ({ matches: false, addEventListener() {}, removeEventListener() {} }));
    vi.spyOn(HTMLElement.prototype, "getBoundingClientRect").mockImplementation(function (this: HTMLElement) {
        return layOut(this);
    });
    for (const [prop, value] of [["clientWidth", VIEW.width], ["clientHeight", VIEW.height]] as const) {
        vi.spyOn(HTMLElement.prototype, prop, "get").mockImplementation(function (this: HTMLElement) {
            return this.classList.contains("overflow-auto") ? value : 0;
        });
    }
});

let wrapper: VueWrapper | null = null;
afterEach(() => {
    wrapper?.unmount();
    wrapper = null;
});

async function settle() {
    for (let i = 0; i < 5; i++) {
        await flushPromises();
        await nextTick();
    }
}

async function viewer() {
    setActivePinia(createPinia());
    const { default: PdfViewer } = await import("./PdfViewer.vue");
    const Host = defineComponent(() => () => h(TooltipProvider, () => h(PdfViewer, { kind: "doc", url: "/paper.pdf", active: true })));
    wrapper = mount(Host, {
        global: { plugins: [createI18n({ legacy: false, locale: "en", missingWarn: false, fallbackWarn: false })] },
        attachTo: document.body,
    });
    await settle();
    return wrapper;
}

/** Page n's top edge below the scroller's top edge (px). */
function gapAbove(w: VueWrapper, n: number): number {
    return w.find(`[data-page='${n}']`).element.getBoundingClientRect().top;
}

describe("the gap around a PDF page", () => {
    it("is one page gap on every side of the column", () => {
        expect(COLUMN_PAD).toBe(PAGE_GAP);
        const width = pageBox(A4, fitWidthScale(VIEW.width, A4.width)).w;
        expect((VIEW.width - width) / 2).toBe(PAGE_GAP);
    });

    it("puts page 1 one gap below the toolbar when a document opens", async () => {
        const w = await viewer();
        expect(w.find(".overflow-auto").element.scrollTop).toBe(0);
        expect(gapAbove(w, 1)).toBe(PAGE_GAP);
        expect(gapAbove(w, 2) - (gapAbove(w, 1) + pageBox(A4, fitWidthScale(VIEW.width, A4.width)).h)).toBe(PAGE_GAP);
    });

    it("leaves one gap above the page a jump goes to, and above page 1 on the way back", async () => {
        const w = await viewer();
        w.findComponent(PdfToolbar).vm.$emit("goPage", 3);
        await settle();
        expect(gapAbove(w, 3)).toBe(PAGE_GAP);
        w.findComponent(PdfToolbar).vm.$emit("goPage", 1);
        await settle();
        expect(gapAbove(w, 1)).toBe(PAGE_GAP);
    });
});
