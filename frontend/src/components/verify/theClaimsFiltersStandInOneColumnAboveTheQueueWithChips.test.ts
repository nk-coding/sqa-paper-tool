// Guard: everything that narrows the Claims queue stands in one column above it, top-down (the group
// bar, the review state with its counts, the checker, the file); the top bar keeps only the title,
// "Citations without claim" and the progress. "Checker disagrees" is a checker choice, "Without
// evidence" a review state; what narrows beyond the review state shows as chips that remove
// themselves, with Reset. A wide column puts the review state beside the group switch, in its row
// (docs/guide/verifying-claims.md).
import { beforeEach, describe, expect, it } from "vitest";
import { mount } from "@vue/test-utils";
import { i18n } from "@/i18n";
import { matchesRefine, type ClaimRefine } from "@/lib/annotations/claimFilters";
import { REVIEW_FILTERS, type Claim, type VerifyItem } from "@/lib/annotations/types";
import view from "@/views/project/VerifyView.vue?raw";
import QueueFilters from "./QueueFilters.vue";
import filters from "./QueueFilters.vue?raw";
import groupBar from "./groups/GroupScopeBar.vue?raw";
import { queueStart } from "./useVerifyHistory";

const anchor = { id: "a", file_id: "main", path: "main.tex", start: 0, end: 5, quote: "Hello", state: "ok" as const, confidence: 1, rel_start: null, rel_end: null };
const claim = (id: string, verdict: string | null): VerifyItem => ({
    id, anchor, kind: "citation", cite_keys: [], status: "partial", verdict: null, note: "", evidence: [], updated_at: "",
    review: { state: "unverified", status: "unverified", note: "", by: null, at: null },
    check: verdict ? ({ verdict } as Claim["check"]) : null, type: "claim", context: null,
});

function mountFilters(refine: ClaimRefine, scope = "all") {
    return mount(QueueFilters, {
        props: { modelValue: refine, scope, filter: "open", items: [claim("c1", "does_not_support")], files: [{ id: "main", path: "main.tex" }], counts: { open: 3 }, groupName: scope === "all" ? null : "RQ1 Coverage" },
        global: { plugins: [i18n] },
    });
}

describe("the Claims filters stand in one column above the queue, with chips", () => {
    beforeEach(() => {
        i18n.global.locale.value = "en";
    });

    it("leaves the review filters out of the top bar and puts them above the queue", () => {
        const bar = view.slice(view.indexOf("<WorkbenchBar>"), view.indexOf("</WorkbenchBar>"));
        expect(bar).not.toMatch(/ReviewStateSelect|QueueFilters|data-verify-filter-select/);
        expect(bar).toMatch(/data-verify-filter="citations"/);
        expect(bar).toMatch(/data-verify-progress/);
        expect(view.indexOf("<GroupScopeBar")).toBeLessThan(view.indexOf("<QueueFilters\n"));
    });

    it("puts the review state beside the group switch once the column is wide, never twice", async () => {
        const bar = view.slice(view.indexOf("<GroupScopeBar"), view.indexOf("</GroupScopeBar>"));
        expect(bar).toMatch(/<ReviewStateSelect v-if="wideQueue"/);
        // The two rows share their seam: the switch takes half the row, as the checker below does.
        expect(bar).toMatch(/:half="wideQueue"/);
        expect(groupBar).toMatch(/HALF = "w-\[calc\(\(100%-0\.25rem\)\/2\)\] flex-none"/);
        expect(filters).toMatch(/<div class="flex items-center gap-1">/);
        expect(view).toMatch(/<QueueFilters[^>]*:review-state="!wideQueue"/);
        expect(view).toMatch(/const wideQueue = computed\(\(\) => queueWidth\.value >= WIDE_QUEUE\)/);
        const w = mount(QueueFilters, {
            props: { modelValue: { status: null, file: null }, items: [], files: [], reviewState: false },
            global: { plugins: [i18n] },
        });
        expect(w.find("[data-verify-filter-select]").exists()).toBe(false);
        expect(w.find("[data-claims-status-filter]").exists()).toBe(true);
    });

    it("makes \"Checker disagrees\" a checker choice and keeps old links to it working", () => {
        expect(REVIEW_FILTERS).not.toContain("disagrees");
        expect(REVIEW_FILTERS).toContain("unsupported");
        const doubted = claim("c1", "does_not_support");
        expect(matchesRefine(doubted, { status: "disagrees", file: null })).toBe(true);
        expect(matchesRefine(claim("c2", "supports"), { status: "disagrees", file: null })).toBe(false);
        expect(queueStart({ filter: "disagrees" })).toMatchObject({ filter: "all", status: "disagrees" });
        expect(queueStart({ checker: "disagrees" })).toMatchObject({ status: "disagrees" });
    });

    it("shows no chips while nothing narrows beyond the review state", () => {
        const w = mountFilters({ status: null, file: null });
        expect(w.find("[data-claims-chips]").exists()).toBe(false);
        expect(w.find("[data-verify-filter-select]").text()).toContain("3");
    });

    it("shows the group, the checker and the file as chips that remove themselves, and Reset clears them", async () => {
        const w = mountFilters({ status: "disagrees", file: "main" }, "g1");
        const chips = w.findAll("[data-claims-chip]");
        expect(chips.map((c) => c.attributes("data-claims-chip"))).toEqual(["group", "checker", "file"]);
        expect(chips.map((c) => c.text())).toEqual(["RQ1 Coverage", "Checker disagrees", "main.tex"]);
        await chips[2].trigger("click");
        expect(w.emitted("update:modelValue")?.at(-1)).toEqual([{ status: "disagrees", file: null }]);
        await chips[0].trigger("click");
        expect(w.emitted("update:scope")?.at(-1)).toEqual(["all"]);
        await w.find("[data-claims-reset]").trigger("click");
        expect(w.emitted("update:modelValue")?.at(-1)).toEqual([{ status: null, file: null }]);
    });
});
