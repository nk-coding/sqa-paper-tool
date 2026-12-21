import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { h } from "vue";
import { flushPromises } from "@vue/test-utils";
import CitedText from "./CitedText.vue";
import ReferenceCardHost from "./ReferenceCardHost.vue";
import { citationApi, mountInPage, projectContext } from "./citationFixture";
import { forgetCitations } from "./useReferenceCard";

/**
 * ADR 12 §6 (docs/guide/related-work.md, "Citations in a paper"): *Add to Literature* on a reference card
 * adds the work and searches it for what backs the citing sentence, and the card follows the search.
 * From a claim's evidence the passages are proposed to the claim (the card says how many); otherwise
 * the reader opens at the best passage with the others marked. A work without a PDF yet makes the
 * search wait (the card says the requester is notified); nothing found or a failure is said too.
 */
const state = vi.hoisted(() => ({ ctx: null as unknown, push: vi.fn() }));
vi.mock("../context", () => ({ useRelated: () => state.ctx }));
vi.mock("vue-router", () => ({ useRouter: () => ({ push: state.push }), useRoute: () => ({ params: {}, query: {} }) }));

const TEXT = "As shown in [2], attention suffices.";
const CITES = [{ start: 12, end: 15, marker: "[2]", ref_key: "ref:2" }];
const card = () => document.body.querySelector<HTMLElement>("[data-reference-card]");
const notice = () => card()?.querySelector("[data-reference-notice]")?.textContent ?? null;
const PASSAGES = [{ key: "s:12", score: 0.9, page: 3 }, { key: "s:30", score: 0.7, page: 5 }];

async function addFrom(api: ReturnType<typeof citationApi>, claimId: string | null) {
    state.ctx = projectContext(api);
    const w = mountInPage(() => h(ReferenceCardHost, null, () => h(CitedText, { text: TEXT, citations: CITES, paperId: "citing", sentence: "s:4", claimId })));
    await w.find("[data-cite-marker]").trigger("click");
    await flushPromises();
    card()!.querySelector<HTMLElement>("[data-reference-add]")!.click();
    await flushPromises();
    return w;
}

describe("adding a cited work from a card searches it for the citing sentence", () => {
    beforeEach(() => {
        vi.useFakeTimers();
        forgetCitations("p1");
        state.push.mockClear();
    });
    afterEach(() => {
        vi.useRealTimers();
        document.body.innerHTML = "";
    });

    it("from a claim's evidence: follows the search and says how many passages it proposed", async () => {
        const api = citationApi({}, { result: { label: "supported", rationale: "", passages: PASSAGES } });
        await addFrom(api, "c1");
        expect(api.findQuotes).toHaveBeenCalledWith("citing", "ref:2", "s:4", "c1");
        expect(notice()).toContain("Searching the work");
        await vi.advanceTimersByTimeAsync(1500);
        await flushPromises();
        expect(api.quoteSearch).toHaveBeenCalledWith(7);
        expect(notice()).toBe("2 passages proposed as evidence of the claim");
        expect(state.push).not.toHaveBeenCalled();
    });

    it("elsewhere: opens the reader at the best passage with the others marked", async () => {
        const api = citationApi({}, { result: { label: "supported", rationale: "", passages: PASSAGES } });
        await addFrom(api, null);
        await vi.advanceTimersByTimeAsync(1500);
        await flushPromises();
        expect(state.push).toHaveBeenCalledWith({ target: "paper", params: { paperId: "cho" }, query: { item: "s:12", also: "s:30" } });
        expect(card()).toBeNull();
    });

    it("waits for a work without a PDF and says the requester is notified; nothing found is said too", async () => {
        const waiting = citationApi({ status: "waiting", waited: true });
        await addFrom(waiting, "c1");
        expect(notice()).toContain("you will be notified");
        await vi.advanceTimersByTimeAsync(3000);
        expect(waiting.quoteSearch).not.toHaveBeenCalled();
        document.body.innerHTML = "";

        await addFrom(citationApi(), null);
        await vi.advanceTimersByTimeAsync(1500);
        await flushPromises();
        expect(notice()).toBe("Nothing in the work clearly backs this sentence.");
        expect(state.push).not.toHaveBeenCalled();
    });
});
