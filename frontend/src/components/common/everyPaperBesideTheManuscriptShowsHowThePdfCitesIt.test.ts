// Guard (docs/develop/compile.md, "Citation labels"): a paper shown beside the manuscript carries the short
// citation the compiled PDF prints for it ("[10]"), so the two are matched at a glance. A paper the PDF does
// not cite says so; without a build's labels nothing is claimed. The pills inside an evidence sentence are
// the cited paper's own numbering and stay apart from it.
import { beforeEach, describe, expect, it } from "vitest";
import { mount } from "@vue/test-utils";
import { createPinia, setActivePinia } from "pinia";
import { h } from "vue";
import { i18n } from "@/i18n";
import { TooltipProvider } from "@/components/ui/tooltip";
import { useCiteLabelsStore, type CiteLabels } from "@/lib/citeLabels";
import EvidenceRow from "@/components/editor/annotations/parts/EvidenceRow.vue";
import CiteLabel from "./CiteLabel.vue";

const sources = import.meta.glob<string>("/src/**/*.vue", { query: "?raw", import: "default", eager: true });
const LABELS: CiteLabels = { build: 4, labels: { smith20: "[10]" }, papers: { p1: ["old-key", "smith20"], p2: ["unused"] } };

let pinia: ReturnType<typeof createPinia>;
beforeEach(() => setActivePinia((pinia = createPinia())));

const show = (component: unknown, props: Record<string, unknown>) =>
    mount(() => h(TooltipProvider, null, () => h(component as typeof CiteLabel, props)), { global: { plugins: [pinia, i18n] } });

describe("a paper beside the manuscript", () => {
    it("carries the label of whichever of its keys the PDF cites", async () => {
        await useCiteLabelsStore().load(async () => LABELS);
        expect(show(CiteLabel, { paperId: "p1" }).find("[data-cite-label]").text()).toBe("[10]");
        expect(show(CiteLabel, { paperId: "p1", class: "mr-1" }).find("[data-cite-label]").classes()).toContain("mr-1");
        expect(show(CiteLabel, { citeKey: "smith20" }).find("[data-cite-label]").text()).toBe("[10]");
    });

    it("says when the PDF does not cite it, but claims nothing before the labels are known", async () => {
        expect(show(CiteLabel, { paperId: "p2", showUncited: true }).text()).toBe("");
        await useCiteLabelsStore().load(async () => LABELS);
        expect(show(CiteLabel, { paperId: "p2", showUncited: true }).find("[data-cite-label-none]").exists()).toBe(true);
        expect(show(CiteLabel, { paperId: "p2" }).text()).toBe("");
    });

    it("heads an evidence row, a suggested candidate too", async () => {
        await useCiteLabelsStore().load(async () => LABELS);
        for (const mode of ["evidence", "candidate"]) {
            const row = show(EvidenceRow, { paperId: "p1", paperRef: "doi:10.1/x", itemKey: "s:3", text: "It works.", mode, canEdit: false });
            expect(row.find("[data-cite-label]").text(), mode).toBe("[10]");
        }
    });

    it("follows the newest build: a late answer never replaces a later one, a failure keeps what is shown", async () => {
        const store = useCiteLabelsStore();
        let late!: (v: CiteLabels) => void;
        const first = store.load(() => new Promise((r) => (late = r)));
        await store.load(async () => LABELS);
        late({ build: 3, labels: { smith20: "[9]" }, papers: LABELS.papers });
        await first;
        expect(store.ofPaper("p1")).toBe("[10]");
        await store.load(async () => Promise.reject(new Error("offline")));
        expect(store.ofPaper("p1")).toBe("[10]");
    });

    it("has its label in every place that names a paper beside the manuscript", () => {
        for (const file of [
            "components/verify/EvidencePane.vue", "components/verify/ClaimDetails.vue", "components/mobile/verify/MobileClaim.vue",
            "components/editor/annotations/parts/EvidenceRow.vue", "components/editor/annotations/parts/ClaimRow.vue",
            "components/editor/pdf/PdfCiteCard.vue", "components/related/PaperRow.vue", "views/project/RelatedPaperView.vue",
        ]) expect(sources[`/src/${file}`], file).toMatch(/<CiteLabel /);
    });
});
