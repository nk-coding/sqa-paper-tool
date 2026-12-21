import { afterEach, describe, expect, it, vi } from "vitest";
import { defineComponent, h, ref } from "vue";
import { flushPromises, mount } from "@vue/test-utils";
import { TooltipProvider } from "reka-ui";
import { createPinia } from "pinia";
import { createI18n } from "vue-i18n";
import annotations from "@/i18n/locales/en/annotations";
import library from "@/i18n/locales/en/library";
import { EDITOR_CTX } from "@/components/editor/context";
import { citationApi, projectContext } from "@/components/related/citations/citationFixture";
import { forgetCitations } from "@/components/related/citations/useReferenceCard";
import type { CheckCite, Claim } from "@/lib/annotations/types";
import ReviewControls from "./ReviewControls.vue";

/**
 * ADR 12 §8 (docs/guide/verifying-claims.md, "Citations in evidence"): when an evidence sentence itself
 * cites other work, the check says so under its rationale ("This evidence cites [2] Cho et al., 2014"),
 * marks a work the project has, and says the verdict does not count it; the marker opens the citing
 * paper's reference card. A stale check and a check without such citations say nothing.
 */
const state = vi.hoisted(() => ({ ctx: null as unknown }));
vi.mock("@/components/related/context", () => ({ useRelated: () => state.ctx }));
vi.mock("vue-router", () => ({ useRouter: () => ({ push: vi.fn() }), useRoute: () => ({ params: {}, query: {} }) }));

const CITE: CheckCite = {
    address: "arxiv:1706.03762#s:4", paper_id: "citing", item_key: "s:4", marker: "[2]", ref_key: "ref:2",
    name: "Cho et al., 2014", title: "Learning phrase representations", year: 2014, in_project: null,
};
const claim = (cites: CheckCite[], stale = false) => ({
    id: "c1", anchor: { state: "ok" }, evidence: [{ address: CITE.address }],
    review: { state: "unverified", status: "unverified", note: "", by: null, at: null },
    check: { verdict: "supports", rationale: "E1 states it.", decisive: null, items: [], added: [], checked_at: null, stale, cites },
} as unknown as Claim);

function shown(c: Claim) {
    state.ctx = projectContext(citationApi());
    const i18n = createI18n({ legacy: false, locale: "en", messages: { en: { annotations, library } } });
    const ctx = { projectId: "p1", shareToken: null, role: ref("editor"), guestName: ref(null) };
    const Host = defineComponent(() => () => h(TooltipProvider, null, () => h(ReviewControls, { claim: c, canReview: false, showRationale: true })));
    return mount(Host, { attachTo: document.body, global: { plugins: [i18n, createPinia()], provide: { [EDITOR_CTX as symbol]: ctx } } });
}

describe("the check says which works its evidence cites, with their reference card", () => {
    afterEach(() => {
        document.body.innerHTML = "";
        forgetCitations("p1");
    });

    it("names each cited work after the rationale and opens its card from the marker", async () => {
        const w = shown(claim([CITE, { ...CITE, marker: "[1]", ref_key: "ref:1", name: "Vaswani et al., 2017", in_project: { paper_id: "attention", ref: "arxiv:1706.03762" } }]));
        const line = w.find("[data-check-cites]");
        expect(line.text()).toContain("This evidence cites [2] Cho et al., 2014; [1] Vaswani et al., 2017 (in the project).");
        expect(line.text()).toContain("the verdict does not count this");
        await line.find("[data-cite-marker='[2]']").trigger("click");
        await flushPromises();
        expect(document.body.querySelector("[data-reference-card]")?.textContent).toContain("Learning phrase representations");
    });

    it("says nothing on a stale check or without cited works", () => {
        expect(shown(claim([CITE], true)).find("[data-check-cites]").exists()).toBe(false);
        expect(shown(claim([])).find("[data-check-cites]").exists()).toBe(false);
    });
});
