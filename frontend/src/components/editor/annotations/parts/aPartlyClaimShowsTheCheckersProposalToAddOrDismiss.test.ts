import { beforeEach, describe, expect, it, vi } from "vitest";
import { ref } from "vue";
import { flushPromises, mount } from "@vue/test-utils";
import { createI18n } from "vue-i18n";
import en from "@/i18n/locales/en/annotations";
import { EDITOR_CTX } from "@/components/editor/context";
import type { Claim } from "@/lib/annotations/types";
import ReviewControls from "./ReviewControls.vue";

/**
 * docs/guide/verifying-claims.md, "Proposed evidence": a partly claim shows the item the checker
 * proposes (address, page, passage, reason); members from the commenter role up add it as evidence or
 * dismiss it. It is gone once the item is linked, the check is stale or a person verified the claim;
 * viewers read it without the buttons.
 */
const api = { claims: { addEvidence: vi.fn(async () => ({})), dismissProposal: vi.fn(async () => ({})) } };
vi.mock("@/lib/annotations/api", () => ({ createAnnotationsApi: () => api }));

const PROPOSAL = {
    address: "arxiv:1706.03762#s:3", paper_id: "p1", paper_ref: "arxiv:1706.03762", item_key: "s:3",
    title: "Attention", page: 2, quote: "The second half.", rationale: "Together they support it.",
};
const claim = (over: { stale?: boolean; status?: string; linked?: boolean; verdict?: string } = {}) => ({
    id: "c1", anchor: { state: "ok" },
    evidence: over.linked ? [{ address: PROPOSAL.address }] : [{ address: "arxiv:1706.03762#s:2" }],
    review: { state: "unverified", status: over.status ?? "unverified", note: "", by: null, at: null },
    check: { verdict: over.verdict ?? "partly", rationale: "Only half.", decisive: null, items: [], added: [], checked_at: null,
             stale: over.stale ?? false, proposal: PROPOSAL },
} as unknown as Claim);

function shown(c: Claim, role = "commenter") {
    const i18n = createI18n({ legacy: false, locale: "en", messages: { en: { annotations: en } } });
    const ctx = { projectId: "p", shareToken: null, role: ref(role), guestName: ref(null) };
    return mount(ReviewControls, {
        props: { claim: c, canReview: false, showRationale: true },
        global: { plugins: [i18n], provide: { [EDITOR_CTX as symbol]: ctx } },
    });
}

describe("a partly claim shows the checker's proposal to add or dismiss", () => {
    beforeEach(() => vi.clearAllMocks());

    it("shows where the item is, its passage and the reason; Add links it, Dismiss drops it", async () => {
        const w = shown(claim());
        const box = w.find("[data-check-proposal]");
        expect(box.text()).toContain("The checker proposes this evidence");
        expect(box.text()).toContain("arxiv:1706.03762#s:3 · p. 2");
        expect(box.text()).toContain("The second half.");
        expect(box.text()).toContain("Together they support it.");
        await box.find("[data-proposal=add]").trigger("click");
        await flushPromises();
        expect(api.claims.addEvidence).toHaveBeenCalledWith("c1", PROPOSAL.address);
        await box.find("[data-proposal=dismiss]").trigger("click");
        await flushPromises();
        expect(api.claims.dismissProposal).toHaveBeenCalledWith("c1");
    });

    it("is gone once linked, stale, verified or no longer partly; viewers get no buttons", () => {
        for (const over of [{ linked: true }, { stale: true }, { status: "verified" }, { verdict: "supports" }]) {
            expect(shown(claim(over)).find("[data-check-proposal]").exists()).toBe(false);
        }
        const viewer = shown(claim(), "viewer").find("[data-check-proposal]");
        expect(viewer.exists()).toBe(true);
        expect(viewer.find("[data-proposal=add]").exists()).toBe(false);
    });
});
