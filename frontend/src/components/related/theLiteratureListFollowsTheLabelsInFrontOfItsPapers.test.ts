import { beforeEach, describe, expect, it } from "vitest";
import { createPinia, setActivePinia } from "pinia";
import { useCiteLabelsStore } from "@/lib/citeLabels";

/** The Literature list stands in the order of the citation labels its rows show ("[2]" before "[10]");
 *  papers the PDF does not cite follow in the order they came. */
const sidebar = import.meta.glob<string>("./RelatedSidebar.vue", { query: "?raw", import: "default", eager: true })["./RelatedSidebar.vue"];
const papers = ["new", "p10", "p2", "old", "p1"].map((id) => ({ id }));
const order = () => useCiteLabelsStore().inOrder(papers).map((p) => p.id);
const load = (labels: Record<string, string>) =>
    useCiteLabelsStore().load(async () => ({ build: 1, labels, papers: Object.fromEntries(papers.map((p) => [p.id, [p.id]])) }));

describe("the Literature list", () => {
    beforeEach(() => setActivePinia(createPinia()));

    it("counts numbers as numbers and puts uncited papers last", async () => {
        await load({ p10: "[10]", p2: "[2]", p1: "[1]" });
        expect(order()).toEqual(["p1", "p2", "p10", "new", "old"]);
    });

    it("sorts alphabetic and author-year labels by name", async () => {
        await load({ p10: "[Knu84]", p2: "[Ada20]", p1: "[Zel99]" });
        expect(order()).toEqual(["p2", "p10", "p1", "new", "old"]);
        await load({ p10: "Smith et al., 2020", p2: "Smith et al., 2019", p1: "Adams, 2021" });
        expect(order()).toEqual(["p1", "p2", "p10", "new", "old"]);
    });

    it("keeps the project's order while no labels are known", () => {
        expect(order()).toEqual(papers.map((p) => p.id));
    });

    it("draws its rows in that order", () => {
        expect(sidebar).toMatch(/const rows = computed\([\s\S]*?cites\.inOrder\(/);
    });
});
