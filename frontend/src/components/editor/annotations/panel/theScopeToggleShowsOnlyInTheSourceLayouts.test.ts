import { afterEach, describe, expect, it } from "vitest";
import { bindReviewScope, effectiveScope, reviewScope, setReviewScope, SCOPE_KEY_PREFIX } from "@/lib/annotations/reviewPanel";
import panel from "./ReviewPanel.vue?raw";
import { fakeReviewPanel } from "./fakeReviewPanel";

/** ADR 11 §3 (decided 3), §2a: *This file | Document* in Source and Both, *This file* first; the PDF layout shows the whole document. */
describe("the scope toggle shows only in the source layouts, and the PDF layout always lists the whole document", () => {
    let stop = () => {};
    afterEach(() => stop());

    it("draws the toggle only outside the PDF layout", () => {
        const at = panel.indexOf("data-review-scope");
        const item = panel.slice(panel.lastIndexOf("<BarItem", at), at);
        expect(item).toContain(`v-if="!p.pdfLayout.value"`);
    });

    it("starts at This file in a project that has not chosen, and offers it first", () => {
        localStorage.clear();
        reviewScope.projectId = null;
        bindReviewScope("fresh");
        expect(reviewScope.scope).toBe("file");
        expect(panel.indexOf(`value: "file"`)).toBeLessThan(panel.indexOf(`value: "document"`));
    });

    it("lists only the active file with This file, without groups, and remembers the choice per project", () => {
        const f = fakeReviewPanel({ layout: "both" });
        stop = f.stop;
        setReviewScope("file");
        expect(localStorage.getItem(`${SCOPE_KEY_PREFIX}p1`)).toBe("file");
        expect(f.panel.groups.value).toBeNull();
        expect(f.panel.sorted.value.rows.map((e) => e.key)).toEqual(["s-main", "t-main"]);
        expect(f.panel.counts.value.comments).toBe(2); // main's open comments, the orphaned one counted
        setReviewScope("document");
        expect(reviewScope.scope).toBe("document");
    });

    it("lists the whole document in the PDF layout whatever the toggle says", () => {
        const f = fakeReviewPanel({ layout: "pdf" });
        stop = f.stop;
        setReviewScope("file");
        expect(f.panel.scope.value).toBe("document");
        expect(f.panel.groups.value?.length).toBe(2);
        expect(effectiveScope("file", true)).toBe("document");
        expect(effectiveScope("file", false)).toBe("file");
    });
});
