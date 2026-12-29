import { beforeEach, describe, expect, it, vi } from "vitest";
import { flushPromises, mount } from "@vue/test-utils";
import { createPinia, setActivePinia } from "pinia";
import { computed } from "vue";
import { createI18n } from "vue-i18n";
import { messages } from "@/i18n";
import { usePdfStore } from "@/stores/pdf";
import claimRow from "./ClaimRow.vue?raw";
import verifyView from "@/views/project/VerifyView.vue?raw";
import PaperPicker from "./PaperPicker.vue";

/**
 * Picking evidence by hand used to unfold inside the claim card: a side panel is too narrow to read a
 * page or to select lines in. It is a dialog now, with the paper's PDF (or the source) beside the list.
 */
const paper = (id: string, key: string, state = "ready") =>
    ({ id, ref: `doi:${id}`, key, title: `Title ${id}`, authors: [], year: 2020, state, current_file_id: `f-${id}` });
const FIG = { key: "fig:1", kind: "figure", label: "Figure 1", text: "The model", locator: { page: 3, rects: [[1, 2, 3, 4]] } };
const HIT = { key: "s:7", kind: "sentence", label: null, text: "Attention is all you need.", locator: { page: 5, rects: [[0, 0, 9, 9]] } };
const api = {
    structure: vi.fn(async () => ({ figures: [FIG], tables: [] })),
    search: vi.fn(async () => [HIT]),
    pdfUrl: (id: string) => `/pdf/${id}`,
};
vi.mock("@/components/related/useRelatedPapers", () => ({
    useRelatedPapers: () => ({
        ctx: { api: computed(() => api) },
        store: { papers: [paper("a", "other"), paper("b", "cited"), paper("c", "wanted", "registered")] },
    }),
}));

function picker() {
    const i18n = createI18n({ legacy: false, locale: "en", messages, missingWarn: false, fallbackWarn: false });
    return mount(PaperPicker, {
        props: { citeKeys: ["cited"] },
        global: {
            plugins: [i18n],
            stubs: {
                PdfViewer: { props: ["kind", "url"], template: '<div data-pdf :data-url="url" :data-kind="kind" />' },
                TooltipButton: { template: "<button><slot /></button>" }, CiteLabel: true, RelatedStatePill: true,
            },
        },
    });
}

beforeEach(() => setActivePinia(createPinia()));

describe("adding evidence by hand", () => {
    it("opens a dialog from the claim card and the Claims area", () => {
        for (const src of [claimRow, verifyView]) expect(src).toMatch(/<EvidenceDialog v-if="picking" v-model:open="picking"/);
    });

    it("lists the cited papers first; only analysed ones can be chosen", () => {
        const rows = picker().findAll("[data-pick-paper]");
        expect(rows.map((r) => r.attributes("data-pick-paper"))).toEqual(["b", "a", "c"]);
        expect(rows.map((r) => r.attributes("disabled") !== undefined)).toEqual([false, false, true]);
    });

    it("shows the chosen paper's PDF, marks the chosen item there and adds it only on the button", async () => {
        const w = picker();
        await w.get("[data-pick-paper=b]").trigger("click");
        await flushPromises();
        expect(w.get("[data-pdf]").attributes("data-url")).toBe("/pdf/b?v=f-b");
        await w.get("[data-pick-item='fig:1']").trigger("click");
        // A document key of its own: a PDF of the same paper behind the dialog does not jump along.
        expect(usePdfStore().focus).toMatchObject({ kind: "evidence:b", page: 3, rects: [[1, 2, 3, 4]] });
        expect(w.get("[data-pdf]").attributes("data-kind")).toBe("evidence:b");
        expect(w.emitted("add")).toBeUndefined();
        await w.get("[data-pick-attach]").trigger("click");
        expect(w.emitted("add")).toEqual([["doi:b", "fig:1"]]);
    });

    it("searches the paper's sentences", async () => {
        const w = picker();
        await w.get("[data-pick-paper=b]").trigger("click");
        await w.get("[data-picker-search]").setValue("attention");
        await vi.waitFor(() => expect(w.find("[data-pick-item='s:7']").exists()).toBe(true));
        expect(api.search).toHaveBeenCalledWith("b", "attention");
    });
});
