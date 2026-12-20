import { describe, expect, it } from "vitest";
import { mount } from "@vue/test-utils";
import { createI18n } from "vue-i18n";
import en from "@/i18n/locales/en/annotations";
import type { UnsupportedStatement } from "@/lib/annotations/types";
import MarkDetails from "./MarkDetails.vue";

/**
 * A passage marked as needing evidence (docs/develop/claim-verification.md "Needs-evidence marks") shows
 * in Verify with the mark's note and who set it: a member by name, an agent with "agent token"; without
 * a note only who and when.
 */
const mark = (over: Partial<UnsupportedStatement>): UnsupportedStatement => ({
    id: "m1", anchor: { state: "ok" } as UnsupportedStatement["anchor"], sentence: "s", note: "", written_via: "user",
    set_by: { id: "u1", display_name: "Bob" }, created_at: "2026-12-20T10:00:00Z", ...over,
});

function details(m: UnsupportedStatement) {
    const i18n = createI18n({ legacy: false, locale: "en", messages: { en: { annotations: en } } });
    return mount(MarkDetails, { props: { item: m }, global: { plugins: [i18n] } });
}

describe("a needs-evidence mark shows its note and who set it", () => {
    it("shows the note and the member who marked it", () => {
        const w = details(mark({ note: "Which study says so?" }));
        expect(w.find("[data-verify-mark-note]").text()).toBe("Which study says so?");
        expect(w.find("[data-verify-mark-by]").text()).toMatch(/^Marked by Bob · Dec 20, 2026/);
    });

    it("names an agent token and leaves the note out when there is none", () => {
        const w = details(mark({ written_via: "token" }));
        expect(w.find("[data-verify-mark-note]").exists()).toBe(false);
        expect(w.find("[data-verify-mark-by]").text()).toMatch(/^Marked by Bob · agent token · /);
    });
});
