import { describe, expect, it } from "vitest";
import { SECTIONS, sectionById } from "@/components/layout/nav";
import { attentionCount } from "@/lib/annotations/reviewPanel";
import type { AnnotationData } from "@/lib/annotations/ranges";
import rail from "@/components/layout/ProjectRail.vue?raw";
import workbench from "../../shell/ProjectWorkbench.vue?raw";
import sidePanel from "../../shell/SidePanel.vue?raw";

/** ADR 11 §1: a Review section right after Search, a side panel for guests too, with a count of what needs someone. */
describe("the project rail has a Review panel after Search, with a badge counting what needs attention", () => {
    it("sits right after Search as a side panel of the manuscript, for guests too", () => {
        const ids = SECTIONS.map((s) => s.id);
        expect(ids.indexOf("review")).toBe(ids.indexOf("search") + 1);
        expect(sectionById("review")).toMatchObject({ panel: true, view: false, manuscript: true, guest: true });
        expect(sidePanel).toMatch(/review: ReviewPanel,/);
    });

    it("carries the badge in the rail item's slot", () => {
        expect(rail).toContain(`<slot name="badge" :section="s.id" />`);
        expect(workbench).toContain(`<ReviewBadge v-if="id === 'review'" />`);
    });

    it("counts open comments, pending suggestions and claims that need work, not unverified or verified ones", () => {
        const a = (file_id: string) => ({ file_id });
        const claim = (status: string, file = "f") => ({ anchor: a(file), review: { status }, check: null });
        const data = {
            threads: [{ anchor: a("f"), resolved_at: null }, { anchor: a("f"), resolved_at: "2026-12-01" }],
            suggestions: [{ anchor: a("f"), status: "pending" }, { anchor: a("g"), status: "pending" }, { anchor: a("f"), status: "accepted" }],
            claims: [claim("unverified"), claim("verified"), claim("rejected"), claim("changed", "g")],
        } as unknown as AnnotationData;
        expect(attentionCount(data, (id) => !!id)).toBe(5);
        expect(attentionCount(data, (id) => id === "f")).toBe(3);
    });
});
