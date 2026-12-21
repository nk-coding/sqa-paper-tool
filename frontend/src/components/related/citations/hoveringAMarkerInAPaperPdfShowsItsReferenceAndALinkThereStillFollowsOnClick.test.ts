import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { h, inject } from "vue";
import { flushPromises } from "@vue/test-utils";
import ReferenceCardHost from "./ReferenceCardHost.vue";
import { REFERENCE_CARD } from "./inject";
import { citationApi, mountInPage, projectContext } from "./citationFixture";
import { forgetCitations } from "./useReferenceCard";

/**
 * ADR 12 §3 (docs/guide/related-work.md, "Citations in a paper"): in an analysed paper's PDF the
 * marker's box shows the reference card on hover (after the delay); a click on it pins the card. A
 * link of the PDF on the marker (a publisher's hyperref link) still follows on click on the desktop.
 * The page here is a stand-in for PdfViewer's `[data-page]` at scale 1 (PaperPdf wires the events).
 */
const state = vi.hoisted(() => ({ ctx: null as unknown }));
vi.mock("../context", () => ({ useRelated: () => state.ctx }));
vi.mock("vue-router", () => ({ useRouter: () => ({ push: vi.fn() }), useRoute: () => ({ params: {}, query: {} }) }));

const card = () => document.body.querySelector<HTMLElement>("[data-reference-card]");
// The marker of ref:2 sits at x 100–112, y 200–210 on page 1 (citationFixture).
const ON = { clientX: 106, clientY: 205 };
const OFF = { clientX: 300, clientY: 400 };

const Page = {
    setup() {
        const api = inject(REFERENCE_CARD)!;
        return () => h("div", {
            "data-page": "1",
            onPointermove: (e: PointerEvent) => api.onPdfPointerMove("citing", e, 1),
            onClickCapture: (e: MouseEvent) => api.onPdfClick("citing", e, 1),
        }, [h("span", { "data-text": "" }, "a sentence [2]"), h("a", { "data-pdf-link": "dest", href: "#" })]);
    },
};

async function pdf() {
    state.ctx = projectContext(citationApi());
    const w = mountInPage(() => h(ReferenceCardHost, { prefetch: "citing" }, () => h(Page)));
    await flushPromises();
    return w;
}
const move = (el: Element, at: { clientX: number; clientY: number }) =>
    el.dispatchEvent(new MouseEvent("pointermove", { ...at, bubbles: true }));

describe("hovering a marker in a paper PDF shows its reference and a link there still follows on click", () => {
    beforeEach(() => {
        vi.useFakeTimers();
        forgetCitations("p1");
    });
    afterEach(() => {
        vi.useRealTimers();
        document.body.innerHTML = "";
    });

    it("shows the card after the hover delay over the marker's box, and hides it away from it", async () => {
        const w = await pdf();
        const text = w.find("[data-text]").element;
        move(text, ON);
        await flushPromises();
        await vi.advanceTimersByTimeAsync(300);
        await flushPromises();
        expect(card()?.textContent).toContain("Learning phrase representations");
        move(text, OFF);
        await flushPromises();
        await vi.advanceTimersByTimeAsync(300);
        expect(card()).toBeNull();
    });

    it("pins the card on a click on the marker; a click elsewhere closes it", async () => {
        const w = await pdf();
        const text = w.find("[data-text]").element;
        text.dispatchEvent(new MouseEvent("click", { ...ON, bubbles: true }));
        await flushPromises();
        expect(card()?.textContent).toContain("Learning phrase representations");
        move(text, OFF);
        await vi.advanceTimersByTimeAsync(600);
        expect(card(), "pinned").not.toBeNull();
        text.dispatchEvent(new MouseEvent("click", { ...OFF, bubbles: true }));
        await flushPromises();
        expect(card()).toBeNull();
    });

    it("lets a link on the marker follow: the click reaches it and pins nothing", async () => {
        const w = await pdf();
        const link = w.find("[data-pdf-link]").element;
        const followed = vi.fn();
        link.addEventListener("click", followed);
        link.dispatchEvent(new MouseEvent("click", { ...ON, bubbles: true, cancelable: true }));
        await flushPromises();
        expect(followed).toHaveBeenCalledTimes(1);
        expect(card()).toBeNull();
    });
});
