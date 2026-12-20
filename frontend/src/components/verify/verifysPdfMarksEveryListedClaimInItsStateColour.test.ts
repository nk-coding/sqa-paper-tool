import { describe, expect, it } from "vitest";
import type { ItemMark } from "@/components/pdf/mark";
import { markerLook } from "@/lib/annotations/review";
import type { Anchor, Claim, VerifyItem } from "@/lib/annotations/types";
import { STATEMENT_COLOR, coverageCounts, coverageMarks } from "./useDocumentMarks";
import { sentenceViewOf } from "./useSentenceMark";
import page from "@/components/pdf/PdfPage.vue?raw";
import pane from "./SentencePane.vue?raw";

/** ADR 9: with "Mark all claims", Verify's PDF marks every listed item in its marker state's colour (a
 *  statement amber and dashed), names each colour in a legend with its count, and counts what the PDF
 *  lacks. The view is Source or PDF; the names stored before (LaTeX, Document) open the same. The
 *  selected one is ringed, and its own underline goes: the ring is the only line around it. */
const anchor: Anchor = { id: "a", file_id: "f", path: "main.tex", start: 0, end: 5, quote: "Hello", state: "ok", confidence: 1, rel_start: null, rel_end: null };
const claim = (id: string, status: "unverified" | "verified" | "rejected" | "changed" = "unverified", check: Claim["check"] = null): VerifyItem => ({
    id, type: "claim", context: null, anchor, kind: "citation", cite_keys: [], status: "unchecked", verdict: null, note: "", evidence: [],
    updated_at: "", review: { state: status === "changed" ? "verified" : status, status, note: "", by: null, at: null }, check,
});
const statement = (id: string): VerifyItem => ({ id, type: "statement", context: null, anchor, sentence: "s", written_via: "token", note: "", set_by: null, created_at: "" });
const placed = (key: string): ItemMark => ({ key, pages: [{ page: 1, rects: [[0, 0, 10, 10]] }], segments: ["x"], tone: "claim" });

describe("Verify's PDF with every claim marked", () => {
    it("reads the views stored before ADR 9 as Source and PDF", () => {
        expect(sentenceViewOf("latex")).toBe("source");
        expect(sentenceViewOf("document")).toBe("pdf");
        expect(sentenceViewOf("pdf")).toBe("pdf");
        expect(sentenceViewOf(null)).toBe("source");
    });

    const doubted = { verdict: "does_not_support" as const, decisive: null, items: [], added: [], checked_at: null, stale: false };
    const items = [claim("v", "verified"), claim("r", "rejected"), claim("u"), claim("d", "unverified", doubted), claim("c", "changed"), statement("s")];

    it("colours each placed item like its pill in the queue, a statement amber and dashed", () => {
        const marks = coverageMarks(items.map((i) => placed(i.id)), items);
        const by = Object.fromEntries(marks.map((m) => [m.key, m]));
        expect(by.v.color).toBe(markerLook("verified").cssVar);
        expect(by.r.color).toBe(markerLook("rejected").cssVar);
        expect(by.u.color).toBe(markerLook("unverified").cssVar);
        expect(by.d.color).toBe(markerLook("disagrees").cssVar);
        expect(by.c.color).toBe(markerLook("changed").cssVar);
        expect(by.s).toMatchObject({ color: STATEMENT_COLOR, look: "statement" });
        expect(by.v.look).toBe("coverage");
    });

    it("marks only what the queue lists", () => {
        const marks = coverageMarks([placed("v"), placed("gone")], items);
        expect(marks.map((m) => m.key)).toEqual(["v"]);
    });

    it("counts the listed items per state, the statements, and those the PDF does not place", () => {
        const counts = coverageCounts(items, new Set(["v", "r", "s"]));
        expect(counts.states).toEqual([
            { state: "unverified", n: 1 }, { state: "verified", n: 1 }, { state: "rejected", n: 1 },
            { state: "changed", n: 1 }, { state: "disagrees", n: 1 },
        ]);
        expect(counts.statements).toBe(1);
        expect(counts.notInPdf).toBe(3);
    });

    it("rings the selected claim without its own underline beneath the ring", () => {
        expect(pane).toMatch(/tone: "current" as const, rings: props\.item\.id/);
        expect(page).toMatch(/it\.key === props\.mark\?\.rings \? " pdf-mark-ringed"/);
        expect(page).toMatch(/\.pdf-mark-item\.pdf-mark-ringed \{\s*box-shadow: none;\s*border-bottom: none;/);
    });
});
