import { describe, expect, it } from "vitest";
import type { ProjectPaper } from "@/types";
import { metadataPending, pollDelay } from "./store";

const NOW = Date.parse("2026-12-11T12:00:00Z");

function paper(over: Partial<ProjectPaper> = {}): ProjectPaper {
    return {
        id: "p1", ref: "arxiv:1512.03385", title: null, authors: [], year: null, venue: null, doi: null,
        arxiv_id: "1512.03385", state: "registered", current_file_id: null, created_at: "2026-12-11T11:59:50Z",
        key: null, note: "", confidential: false, source: "search", added_at: "2026-12-11T11:59:55Z", claim_count: 0,
        ...over,
    };
}

describe("the related-work list polls until titles and analyses arrive", () => {
    it("treats a paper registered by identifier a moment ago and still untitled as pending", () => {
        expect(metadataPending(paper(), NOW)).toBe(true);
        expect(pollDelay([paper()], NOW)).toBe(2000);
    });

    it("stops once the title is there, the lookup is long over, or there is no identifier", () => {
        expect(metadataPending(paper({ title: "Deep Residual Learning" }), NOW)).toBe(false);
        expect(metadataPending(paper({ added_at: "2026-12-11T11:50:00Z" }), NOW)).toBe(false);
        expect(metadataPending(paper({ arxiv_id: null }), NOW)).toBe(false);
        expect(pollDelay([paper({ title: "x" })], NOW)).toBeNull();
    });

    it("polls slower while a PDF is being analysed", () => {
        expect(pollDelay([paper({ title: "x", state: "processing" })], NOW)).toBe(5000);
    });
});
