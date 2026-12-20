// Guard (ADR 5 §1, §2): a card of the PDF layout's rail sits at its item's place in the viewer's
// page column and follows the zoom and the page layout; previous / next walk the items in PDF order;
// focusing one asks the viewer to bring its line into view.
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { defineComponent, h, nextTick, ref, shallowRef } from "vue";
import { mount } from "@vue/test-utils";
import type { PdfViewerGeometry } from "@/components/pdf/geometry";
import type { MarginEntry } from "@/lib/annotations/marginEntries";
import type { PdfPlace } from "@/lib/annotations/pdfPlaces";
import { usePdfGeometry, type MarginGeometry } from "./geometry";

const entry = (key: string) => ({ key, kind: "thread", item: { id: key } }) as unknown as MarginEntry;
const place = (page: number, top: number, x = 72): PdfPlace => ({ page, top, x, exact: true });

beforeEach(() => {
    vi.stubGlobal("ResizeObserver", class { observe() {} unobserve() {} disconnect() {} });
});
afterEach(() => vi.unstubAllGlobals());

function setup() {
    const reveal = vi.fn();
    // Writable here; the viewer hands them out read-only.
    const tops = ref(new Float64Array([16, 900, 1784]));
    const scale = ref(1);
    const ready = ref(true);
    const viewer = shallowRef<PdfViewerGeometry>({ tops, scale, scroller: ref(null), ready, reveal });
    const places = shallowRef<ReadonlyMap<string, PdfPlace>>(new Map([["a", place(2, 100)], ["b", place(1, 400)], ["c", place(2, 100, 300)]]));
    let geo!: MarginGeometry;
    mount(defineComponent(() => {
        geo = usePdfGeometry({ viewer, places }, ref(null));
        return () => h("div");
    }));
    return { geo, tops, scale, ready, places, reveal };
}

describe("the PDF rail's geometry", () => {
    it("puts a card at its place's page top plus its offset, at the viewer's zoom", async () => {
        const { geo, tops, scale } = setup();
        expect(geo.topOf(entry("a"))).toBe(1000);
        scale.value = 1.5;
        tops.value = new Float64Array([16, 1300, 2584]);
        await nextTick();
        expect(geo.topOf(entry("a"))).toBe(1300 + 150);
        expect(geo.topOf(entry("missing"))).toBeNull();
    });

    it("places nothing before the PDF is laid out", () => {
        const { geo, ready } = setup();
        ready.value = false;
        expect(geo.topOf(entry("a"))).toBeNull();
        expect(geo.bound.value).toBe(false);
    });

    it("walks the items in PDF order and brings a focused one into view", () => {
        const { geo, reveal } = setup();
        expect(geo.order([entry("a"), entry("c"), entry("b"), entry("missing")]).map((e) => e.key)).toEqual(["b", "a", "c"]);
        geo.reveal(entry("a"));
        expect(reveal).toHaveBeenCalledWith(expect.stringMatching(/^a:/), 1000, 1012);
    });
});
