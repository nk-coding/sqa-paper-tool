import { describe, expect, it } from "vitest";
import { mount } from "@vue/test-utils";
import { createI18n } from "vue-i18n";
import en from "@/i18n/locales/en/annotations";
import type { Claim } from "@/lib/annotations/types";
import ReviewControls from "./ReviewControls.vue";

/** ADR 2 §6: the deterministic number check's result is shown beside the checker's rationale, and a
 * "partly" that only the number check made says so. */
const claim = (numbers: { matched: string[]; missing: string[] } | undefined, stale = false, capped = false) => ({
    id: "c1", anchor: { state: "ok" }, evidence: [],
    review: { state: "unverified", status: "unverified", note: "", by: null, at: null },
    check: { verdict: "partly", rationale: "No candidate sentence matches.", decisive: null, items: [], added: [], checked_at: null, stale, numbers, ...(capped ? { capped_by: "numbers" } : {}) },
} as unknown as Claim);

function shown(c: Claim) {
    const i18n = createI18n({ legacy: false, locale: "en", messages: { en: { annotations: en } } });
    const w = mount(ReviewControls, { props: { claim: c, canReview: false, showRationale: true }, global: { plugins: [i18n] } });
    return w.find("[data-check-numbers]");
}

describe("the number check names numbers the evidence lacks", () => {
    it("lists missing and matched numbers under the rationale", () => {
        const p = shown(claim({ matched: ["70.7%"], missing: ["66.3%"] }));
        expect(p.text()).toContain("Not found in the evidence: 66.3%");
        expect(p.text()).toContain("Found in the evidence: 70.7%");
        expect(p.find("[data-check-capped]").exists()).toBe(false);
    });

    it("says when only the number check made the verdict partly", () => {
        const p = shown(claim({ matched: [], missing: ["354000"] }, false, true));
        expect(p.find("[data-check-capped]").text()).toContain("Partly only because of the number check");
    });

    it("says nothing without a result or once the result is stale", () => {
        expect(shown(claim(undefined)).exists()).toBe(false);
        expect(shown(claim({ matched: [], missing: ["66.3%"] }, true)).exists()).toBe(false);
    });
});
