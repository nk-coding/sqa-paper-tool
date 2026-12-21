import { beforeEach, describe, expect, it, vi } from "vitest";
import { defineComponent, h, ref } from "vue";
import { TooltipProvider } from "reka-ui";
import { flushPromises, mount } from "@vue/test-utils";
import { createI18n } from "vue-i18n";
import en from "@/i18n/locales/en/annotations";
import { EDITOR_CTX } from "@/components/editor/context";
import type { Claim } from "@/lib/annotations/types";
import type { EvidenceProposal } from "@/lib/citedQuotes";
import ReviewControls from "./ReviewControls.vue";

/**
 * ADR 12 §6 (docs/guide/verifying-claims.md, "Citations in evidence"): the passages a search in a cited
 * work found for a claim's evidence sentence are listed on the claim with their address, page, text,
 * reason and the sentence that cited the work. Commenters and up add one as evidence or dismiss it; it
 * leaves the list at once. A passage already linked is not listed; viewers get no buttons.
 */
const api = { claims: { addEvidence: vi.fn(async () => ({})), dismissCitedProposal: vi.fn(async () => undefined) } };
vi.mock("@/lib/annotations/api", () => ({ createAnnotationsApi: () => api }));
const push = vi.fn();
vi.mock("vue-router", () => ({ useRouter: () => ({ push }) }));

const proposal = (id: number, key: string, text: string): EvidenceProposal => ({
    id, paper_id: "cho", paper_ref: "doi:10.3115/v1/d14-1179", title: "Learning phrase representations", item_key: key,
    address: `doi:10.3115/v1/d14-1179#${key}`, score: 0.8, reason: "States the result the sentence cites.",
    cited_from: "arxiv:1706.03762#s:4", text, locator: { page: 3, rects: [] },
});
const PROPOSALS = [proposal(1, "s:12", "The encoder learns phrase representations."), proposal(2, "s:30", "A second passage.")];
const claim = (linked: string[] = []) => ({
    id: "c1", anchor: { state: "ok" }, evidence: linked.map((address) => ({ address })),
    review: { state: "unverified", status: "unverified", note: "", by: null, at: null }, check: null, proposals: PROPOSALS,
} as unknown as Claim);

function shown(c: Claim, role = "commenter") {
    const i18n = createI18n({ legacy: false, locale: "en", messages: { en: { annotations: en } } });
    const ctx = { projectId: "p", shareToken: null, role: ref(role), guestName: ref(null) };
    const Host = defineComponent(() => () => h(TooltipProvider, null, () => h(ReviewControls, { claim: c, canReview: false, showRationale: true })));
    return mount(Host, {
        global: { plugins: [i18n], provide: { [EDITOR_CTX as symbol]: ctx } },
    });
}
const rows = (w: ReturnType<typeof shown>) => w.findAll("[data-proposal-row]");

describe("passages found in a cited work are proposed to the claim to add or dismiss", () => {
    beforeEach(() => vi.clearAllMocks());

    it("lists each passage with its place, text, reason and the citing sentence; a row opens it in the reader", async () => {
        const w = shown(claim());
        const box = w.find("[data-claim-proposals]");
        expect(box.text()).toContain("Found in the cited work (2)");
        expect(rows(w)[0].text()).toContain("doi:10.3115/v1/d14-1179#s:12 · p. 3");
        expect(rows(w)[0].text()).toContain("The encoder learns phrase representations.");
        expect(rows(w)[0].text()).toContain("States the result the sentence cites.");
        expect(rows(w)[0].text()).toContain("Cited in arxiv:1706.03762#s:4");
        await rows(w)[0].find("[data-proposal-open]").trigger("click");
        expect(push).toHaveBeenCalledWith({ path: "/p/p/related/cho", query: { item: "s:12" } });
    });

    it("adds one as evidence or dismisses it; either leaves the list", async () => {
        const w = shown(claim());
        await rows(w)[0].find("[data-proposal-accept]").trigger("click");
        await flushPromises();
        expect(api.claims.addEvidence).toHaveBeenCalledWith("c1", "cho", "s:12");
        expect(rows(w).map((r) => r.attributes("data-proposal-row"))).toEqual(["doi:10.3115/v1/d14-1179#s:30"]);
        await rows(w)[0].find("[data-proposal-dismiss]").trigger("click");
        await flushPromises();
        expect(api.claims.dismissCitedProposal).toHaveBeenCalledWith("c1", 2);
        expect(w.find("[data-claim-proposals]").exists()).toBe(false);
    });

    it("leaves out a passage already linked; viewers read the list without buttons", () => {
        expect(rows(shown(claim(["doi:10.3115/v1/d14-1179#s:12"])))).toHaveLength(1);
        const viewer = shown(claim(), "viewer");
        expect(rows(viewer)).toHaveLength(2);
        expect(viewer.find("[data-proposal-accept]").exists()).toBe(false);
    });
});
