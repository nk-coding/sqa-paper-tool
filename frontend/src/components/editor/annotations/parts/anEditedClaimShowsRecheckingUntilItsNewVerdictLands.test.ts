import { describe, expect, it } from "vitest";
import { mount } from "@vue/test-utils";
import { createI18n } from "vue-i18n";
import en from "@/i18n/locales/en/annotations";
import type { Claim } from "@/lib/annotations/types";
import ReviewControls from "./ReviewControls.vue";

/**
 * An edit of a claim's passage (or of the sentences before it the checker reads) makes its check
 * stale; the debounced sweep checks it again and announces that with a `claims` event. Until the new
 * verdict lands the claim says "re-checking…" and the old rationale is marked as the one from before.
 */
const claim = (stale: boolean) => ({
    id: "c1", anchor: { state: "ok" }, evidence: [],
    review: { state: "unverified", status: "unverified", note: "", by: null, at: null },
    check: { verdict: "does_not_support", rationale: "E1 does not mention convergence.", decisive: null, items: [], added: [], checked_at: null, stale },
} as unknown as Claim);

function shown(c: Claim) {
    const i18n = createI18n({ legacy: false, locale: "en", messages: { en: { annotations: en } } });
    return mount(ReviewControls, { props: { claim: c, canReview: false, showRationale: true }, global: { plugins: [i18n] } });
}

describe("an edited claim shows re-checking until its new verdict lands", () => {
    it("shows the verdict and its rationale while the check is current", () => {
        const w = shown(claim(false));
        expect(w.find("[data-check]").attributes("data-check")).toBe("does_not_support");
        expect(w.find("[data-check-rationale]").text()).toBe("E1 does not mention convergence.");
    });

    it("says re-checking and marks the old rationale as from before the change", () => {
        const w = shown(claim(true));
        expect(w.find("[data-check]").attributes("data-check")).toBe("rechecking");
        expect(w.find("[data-check]").text()).toContain("re-checking…");
        expect(w.find("[data-check-rationale]").text()).toBe("Before the change: E1 does not mention convergence.");
    });
});
