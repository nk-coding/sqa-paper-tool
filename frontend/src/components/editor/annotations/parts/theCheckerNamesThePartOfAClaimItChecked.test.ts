import { describe, expect, it } from "vitest";
import { mount } from "@vue/test-utils";
import { createI18n } from "vue-i18n";
import en from "@/i18n/locales/en/annotations";
import type { Claim } from "@/lib/annotations/types";
import ReviewControls from "./ReviewControls.vue";

/**
 * A citation supports the words it is attached to, not the whole sentence: the checker judges that
 * part and names it (`check.checked`); the claim shows it under the rationale while the check is current.
 */
const claim = (checked: string | undefined, stale = false) => ({
    id: "c1", anchor: { state: "ok" }, evidence: [],
    review: { state: "unverified", status: "unverified", note: "", by: null, at: null },
    check: { verdict: "supports", rationale: "E1 defines chaos engineering.", decisive: null, items: [], added: [], checked_at: null, stale, checked },
} as unknown as Claim);

function part(c: Claim) {
    const i18n = createI18n({ legacy: false, locale: "en", messages: { en: { annotations: en } } });
    return mount(ReviewControls, { props: { claim: c, canReview: false, showRationale: true }, global: { plugins: [i18n] } }).find("[data-check-checked]");
}

describe("the checker names the part of a claim it checked", () => {
    it("shows the checked words under the rationale", () => {
        expect(part(claim("chaos engineering: it injects production faults")).text()).toBe("Checked: “chaos engineering: it injects production faults”");
    });

    it("says nothing without them or while the claim is re-checked", () => {
        expect(part(claim(undefined)).exists()).toBe(false);
        expect(part(claim("chaos engineering", true)).exists()).toBe(false);
    });
});
