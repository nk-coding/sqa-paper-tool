import { describe, expect, it } from "vitest";
import { cleanQuote, locateQuote } from "./evidence";
import { findMatches, joinTextItems, matchItemRanges } from "./pdfSearch";

// A pdf.js text layer: items glued without separators, a hyphenated line break,
// a ligature, typographic quotes.
const ITEMS = [
    "3.2 Evaluation",
    "Die Ergebnisse zeigen, dass der Ansatz die Lauf-",
    "zeit um 35 % reduziert. Die Stichprobe umfasste",
    " 24 Teilnehmende. Die Eﬃzienz wurde „deutlich“ gesteigert.",
];
const { text: LAYER, starts } = joinTextItems(ITEMS);
const slice = (m: { start: number; end: number }) => LAYER.slice(m.start, m.end);

describe("cleanQuote", () => {
    it("drops cut marks and surrounding quotation marks", () => {
        expect(cleanQuote("… der Ansatz die Laufzeit …")).toBe("der Ansatz die Laufzeit");
        expect(cleanQuote('"Die Stichprobe umfasste 24 Teilnehmende."')).toBe(
            "Die Stichprobe umfasste 24 Teilnehmende.",
        );
        expect(cleanQuote("Die Ergebnisse [...] reduziert...")).toBe("Die Ergebnisse   reduziert");
    });
});

describe("locateQuote — where a citation is highlighted", () => {
    it("finds a backend quote across glued items and a line-break hyphen", () => {
        const hits = locateQuote(LAYER, "der Ansatz die Laufzeit um 35 % reduziert.", ["Laufzeit"]);
        expect(hits.kind).toBe("quote");
        expect(hits.ranges).toHaveLength(1);
        expect(slice(hits.ranges[0])).toBe("der Ansatz die Lauf-zeit um 35 % reduziert.");
    });

    it("handles the backend's line breaks, ellipses, ligatures and straight quotes", () => {
        const hits = locateQuote(
            LAYER,
            '…Stichprobe umfasste\n24 Teilnehmende. Die Effizienz wurde "deutlich" gesteigert.',
        );
        expect(hits.kind).toBe("quote");
        expect(slice(hits.ranges[0])).toContain("Eﬃzienz");
        expect(slice(hits.ranges[0])).toMatch(/^Stichprobe/);
    });

    it("lights the matching runs of a quote that differs in a word", () => {
        const hits = locateQuote(
            LAYER,
            "Die Ergebnisse zeigen, dass der Ansatz die Laufzeit um 35 % reduziert. Die Stichprobe umfasste 42 Teilnehmende.",
        );
        expect(hits.kind).toBe("quote");
        expect(hits.ranges.map(slice).join(" ")).toContain("Die Ergebnisse zeigen");
    });

    it("falls back to the match terms when the quote is not on the page", () => {
        const hits = locateQuote(LAYER, "Ein ganz anderer Satz von einer anderen Seite.", [
            "Stichprobe",
            "stichprobe",
            "Effizienz",
            "a",
        ]);
        expect(hits.kind).toBe("terms");
        expect(hits.ranges.map(slice)).toEqual(["Stichprobe", "Eﬃzienz"]);
    });

    it("finds nothing — the caller only jumps", () => {
        expect(locateQuote(LAYER, "Nichts davon steht hier.", ["Quantencomputer"])).toEqual({
            kind: "none",
            ranges: [],
        });
        expect(locateQuote(LAYER, undefined, undefined)).toEqual({ kind: "none", ranges: [] });
        expect(locateQuote(LAYER, "   ", [])).toEqual({ kind: "none", ranges: [] });
    });
});

describe("in-document search helpers", () => {
    it("counts literal, case-insensitive hits", () => {
        expect(findMatches(LAYER, "die").length).toBe(4);
        expect(findMatches(LAYER, "  ")).toEqual([]);
    });

    it("splits a match into per-item ranges", () => {
        const [m] = findMatches(LAYER, "Lauf-zeit");
        const parts = matchItemRanges(m, starts);
        expect(parts.map((p) => p.itemIndex)).toEqual([1, 2]);
        expect(ITEMS[1].slice(parts[0].from, parts[0].to)).toBe("Lauf-");
        expect(ITEMS[2].slice(parts[1].from, parts[1].to)).toBe("zeit");
    });
});
