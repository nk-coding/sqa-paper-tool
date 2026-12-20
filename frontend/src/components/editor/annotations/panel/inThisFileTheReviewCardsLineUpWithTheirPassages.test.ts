// Guard (ADR 11 §2a, decided 2026-12-20): in *This file* the Review panel shows the active file's items
// as cards level with their lines in the editor, and in the *PDF* layout (the PDF shown here) as cards
// level with their places in the PDF; *Document*, and the *PDF* layout while the PDF is in its own
// window, list rows by file. The cards' positions come from the screen, so they line up although the
// panel sits left of the editor.
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { nextTick, reactive, ref, shallowRef } from "vue";
import { mount } from "@vue/test-utils";
import { i18n } from "@/i18n";
import type { PdfViewerGeometry } from "@/components/pdf/geometry";
import type { MarginEntry } from "@/lib/annotations/marginEntries";
import type { PdfPlace } from "@/lib/annotations/pdfPlaces";
import { reviewMode } from "@/lib/annotations/reviewPanel";
import AlignedCards from "./AlignedCards.vue";
import panel from "./ReviewPanel.vue?raw";

beforeEach(() => {
    vi.stubGlobal("ResizeObserver", class { observe() {} unobserve() {} disconnect() {} });
    vi.spyOn(HTMLElement.prototype, "clientHeight", "get").mockReturnValue(2000); // jsdom lays nothing out
});
afterEach(() => {
    vi.unstubAllGlobals();
    vi.restoreAllMocks();
});
/** The geometry measures in the next frame. */
const frame = () => new Promise((r) => requestAnimationFrame(() => r(null)));

const entry = (key: string) => ({ key, kind: "thread", item: { id: key, anchor: { file_id: "main", start: 0, path: "main.tex" } } }) as unknown as MarginEntry;

function mountCards() {
    const reveal = vi.fn();
    const viewer = shallowRef<PdfViewerGeometry>({ tops: ref(new Float64Array([16, 900])), scale: ref(1), scroller: ref(document.createElement("div")), ready: ref(true), reveal });
    const places = shallowRef<ReadonlyMap<string, PdfPlace>>(new Map([["a", { page: 1, top: 100, x: 72, exact: true }], ["b", { page: 2, top: 40, x: 72, exact: true }]]));
    const store = reactive({ focus: null as { id: string } | null, draft: null, reattaching: null, picked: null, clearFocus: vi.fn(), liveRange: () => null, placedIn: () => true });
    const a = { ctx: {}, store, busy: ref(null), confirmReattach: vi.fn(), pathOf: () => "main.tex", reveal: vi.fn(), anchorFixes: () => ({}) };
    const drop = { over: ref<string | null>(null), dragover: vi.fn(), dragleave: vi.fn(), drop: vi.fn() };
    const wrapper = mount(AlignedCards, {
        props: { entries: [entry("a"), entry("b")], fileId: null, pdf: { viewer, places }, a: a as never, claimActions: { handlers: () => ({}) } as never, drop: drop as never },
        global: { plugins: [i18n], stubs: { ReviewItemBody: true, ReattachForm: true } },
    });
    return { wrapper, store };
}

describe("the Review panel's cards line up with their passages", () => {
    it("shows cards in This file and in the PDF layout with the PDF here, rows otherwise", () => {
        expect(reviewMode("file", false, false)).toBe("editor");
        expect(reviewMode("document", false, true)).toBe("list");
        expect(reviewMode("document", true, true)).toBe("pdf");
        expect(reviewMode("file", true, false)).toBe("list"); // the PDF in its own window
        expect(panel).toMatch(/<AlignedCards\s+v-if="aligned/);
    });

    it("puts each card level with its place in the PDF, and the focused one expands where it is", async () => {
        const { wrapper, store } = mountCards();
        await frame();
        await nextTick();
        const top = (key: string) => (wrapper.find(`[data-margin-card="${key}"]`).element as HTMLElement).style.translate;
        expect(top("a")).toBe("0px 116px"); // page 1 starts at 16, the passage 100 below
        expect(top("b")).toBe("0px 940px");
        store.focus = { id: "b" };
        await nextTick();
        expect(wrapper.find('[data-margin-card="b"]').attributes("data-expanded")).toBeDefined();
        expect(wrapper.find('[data-margin-card="a"]').attributes("data-expanded")).toBeUndefined();
    });

    it("opens a card on click (the panel focuses it and shows its passage)", async () => {
        const { wrapper } = mountCards();
        await frame();
        await nextTick();
        await wrapper.find('[data-margin-card="a"]').trigger("click");
        expect(wrapper.emitted("open")?.[0]?.[0]).toMatchObject({ key: "a" });
    });
});
