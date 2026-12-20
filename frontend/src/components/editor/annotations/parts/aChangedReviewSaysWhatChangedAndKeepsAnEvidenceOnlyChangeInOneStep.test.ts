import { describe, expect, it } from "vitest";
import { mount } from "@vue/test-utils";
import { defineComponent, h } from "vue";
import { TooltipProvider } from "reka-ui";
import { createI18n } from "vue-i18n";
import en from "@/i18n/locales/en/annotations";
import type { Claim, ReviewChange } from "@/lib/annotations/types";
import ReviewControls from "./ReviewControls.vue";

/** A changed claim says what changed since its review; an evidence-only change offers "still verified",
 * which re-sends the same state and note (on the new fingerprint, via the queue's review). */
const claim = (changed: ReviewChange | undefined, state = "verified") => ({
    id: "c1", anchor: { state: "ok" }, evidence: [], fingerprint: "fp2",
    review: { state, status: "changed", note: "kept note", by: null, at: "2026-12-18T10:00:00Z", changed },
    check: null,
} as unknown as Claim);

function mounted(c: Claim, canKeep = true) {
    const i18n = createI18n({ legacy: false, locale: "en", messages: { en: { annotations: en } } });
    const Host = defineComponent(() => () => h(TooltipProvider, null, () => h(ReviewControls, { claim: c, canReview: false, canKeep, showRationale: true })));
    return mount(Host, { global: { plugins: [i18n] } });
}

describe("a changed review says what changed", () => {
    it("lists the evidence changes and keeps the review in one step", async () => {
        const w = mounted(claim({ text: false, evidence: [{ address: "arxiv:1#s:3", change: "added" }, { address: "arxiv:1#s:1", change: "new_version" }] }));
        const box = w.find("[data-review-changed]");
        expect(box.text()).toContain("Only the evidence changed");
        expect(box.findAll("[data-review-change]").map((li) => li.findAll("span").map((x) => x.text()))).toEqual([["added", "arxiv:1#s:3"], ["new version", "arxiv:1#s:1"]]);
        await w.find("[data-review=keep]").trigger("click");
        expect(w.findComponent(ReviewControls).emitted("review")).toEqual([["verified", "kept note"]]);
    });

    it("offers no shortcut when the sentence changed or nothing is known", () => {
        const text = mounted(claim({ text: true, evidence: [] }));
        expect(text.find("[data-review-changed]").text()).toContain("The sentence changed");
        expect(text.find("[data-review=keep]").exists()).toBe(false);
        const unknown = mounted(claim(undefined));
        expect(unknown.find("[data-review-changed]").text()).toContain("sentence or its evidence changed");
        expect(unknown.find("[data-review=keep]").exists()).toBe(false);
    });

    it("keeps a rejection as a rejection and needs the right to review", async () => {
        const w = mounted(claim({ text: false, evidence: [] }, "rejected"));
        expect(w.find("[data-review=keep]").text()).toContain("Still rejected");
        expect(mounted(claim({ text: false, evidence: [] }), false).find("[data-review=keep]").exists()).toBe(false);
    });
});
