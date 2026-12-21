import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { h } from "vue";
import { flushPromises } from "@vue/test-utils";
import CitedText from "./CitedText.vue";
import ReferenceCardHost from "./ReferenceCardHost.vue";
import { citationApi, mountInPage, projectContext } from "./citationFixture";
import { forgetCitations } from "./useReferenceCard";

/**
 * ADR 12 §4 (docs/guide/verifying-claims.md, "Citations in evidence"): an evidence sentence draws its
 * markers as pills; hovering one shows the reference card after the hover delay, a click pins it. A
 * reference that is a project paper offers Open; one that is not offers Add to Literature (editors),
 * which adds it (and searches it for the sentence) and then offers Open. Without a card host the sentence is plain text.
 */
const state = vi.hoisted(() => ({ ctx: null as unknown, push: vi.fn() }));
vi.mock("../context", () => ({ useRelated: () => state.ctx }));
vi.mock("vue-router", () => ({ useRouter: () => ({ push: state.push }), useRoute: () => ({ params: {}, query: {} }) }));

const TEXT = "As shown in [1, 2], attention suffices.";
const CITES = [
    { start: 12, end: 15, marker: "[1,", ref_key: "ref:1" },
    { start: 15, end: 18, marker: " 2]", ref_key: "ref:2" },
];
const card = () => document.body.querySelector<HTMLElement>("[data-reference-card]");

function sentence(api: ReturnType<typeof citationApi>, canEdit = true) {
    state.ctx = projectContext(api, canEdit);
    return mountInPage(() => h(ReferenceCardHost, null, () => h(CitedText, { text: TEXT, citations: CITES, paperId: "citing", sentence: "s:4", claimId: "c1" })));
}

describe("an evidence sentence shows its markers as pills with the same reference card", () => {
    beforeEach(() => {
        vi.useFakeTimers();
        forgetCitations("p1");
    });
    afterEach(() => {
        vi.useRealTimers();
        document.body.innerHTML = "";
    });

    it("draws each marker's number as a pill and keeps the text", () => {
        const w = sentence(citationApi());
        expect(document.body.textContent).toBe(TEXT);
        expect(w.findAll("[data-cite-marker]").map((p) => p.text())).toEqual(["1", "2"]);
    });

    it("shows the card on hover after the delay: a project paper offers Open", async () => {
        const api = citationApi();
        const w = sentence(api);
        await w.findAll("[data-cite-marker]")[0].trigger("pointerenter");
        await vi.advanceTimersByTimeAsync(299);
        expect(card()).toBeNull();
        await vi.advanceTimersByTimeAsync(1);
        await flushPromises();
        expect(card()?.textContent).toContain("Attention is all you need");
        card()!.querySelector<HTMLElement>("[data-reference-open]")!.click();
        expect(state.push).toHaveBeenCalledWith({ target: "paper", params: { paperId: "attention" }, query: {} });
    });

    it("pins the card on click; a work outside the project is added for this sentence and claim and then opens", async () => {
        const api = citationApi();
        const w = sentence(api);
        await w.findAll("[data-cite-marker]")[1].trigger("click");
        await flushPromises();
        expect(card()?.textContent).toContain("Learning phrase representations");
        card()!.querySelector<HTMLElement>("[data-reference-add]")!.click();
        await flushPromises();
        expect(api.findQuotes).toHaveBeenCalledWith("citing", "ref:2", "s:4", "c1");
        expect(card()!.querySelector("[data-reference-open]")).not.toBeNull();
        expect(api.citations).toHaveBeenCalledTimes(1);
    });

    it("offers no Add to viewers", async () => {
        const w = sentence(citationApi(), false);
        await w.findAll("[data-cite-marker]")[1].trigger("click");
        await flushPromises();
        expect(card()?.textContent).toContain("Learning phrase representations");
        expect(card()!.querySelector("[data-reference-add]")).toBeNull();
    });
});
