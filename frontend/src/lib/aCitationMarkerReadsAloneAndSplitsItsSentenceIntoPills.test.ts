import { describe, expect, it } from "vitest";
import { markerLabel, markersAt, splitAtMarkers, type PdfMarker } from "./paperCitations";

/**
 * ADR 12 §3/§4 (docs/develop/ingest.md, "Citations"): a marker piece of a printed list reads as the
 * reader writes it alone; an evidence sentence splits around its markers so each marker's number is a
 * pill and its brackets and list commas stay text; the PDF hover finds the marker under a point.
 */
describe("a citation marker reads alone and splits its sentence into pills", () => {
    it("labels list pieces and ranges as bracketed numbers and keeps author-year words", () => {
        expect(markerLabel("[43,")).toBe("[43]");
        expect(markerLabel(" 46,")).toBe("[46]");
        expect(markerLabel("42]")).toBe("[42]");
        expect(markerLabel("[3–5]")).toBe("[3–5]");
        expect(markerLabel("(Smith et al., 2020")).toBe("Smith et al., 2020");
    });

    it("makes each marker's core a pill naming every reference it covers", () => {
        const text = "Transformers [43, 46] beat RNNs.";
        const parts = splitAtMarkers(text, [
            { start: 13, end: 17, marker: "[43,", ref_key: "ref:43" },
            { start: 17, end: 21, marker: " 46]", ref_key: "ref:46" },
            { start: 17, end: 21, marker: " 46]", ref_key: "ref:47" },
        ]);
        expect(parts.map((p) => p.text).join("")).toBe(text);
        const pills = parts.filter((p) => "refKeys" in p);
        expect(pills).toEqual([
            { text: "43", refKeys: ["ref:43"], marker: "[43," },
            { text: "46", refKeys: ["ref:46", "ref:47"], marker: " 46]" },
        ]);
    });

    it("leaves out markers whose offsets do not fit the text", () => {
        expect(splitAtMarkers("Short.", [{ start: 3, end: 40, marker: "[1]", ref_key: "ref:1" }])).toEqual([{ text: "Short." }]);
        expect(splitAtMarkers("Plain.", undefined)).toEqual([{ text: "Plain." }]);
    });

    it("finds the marker under a point of its page, with every reference of that box", () => {
        const at = (ref_key: string, page: number, rects: number[][]): PdfMarker => ({ sentence: "s:1", ref_key, marker: "[3–5]", label: "[3–5]", page, rects });
        const markers = [at("ref:3", 2, [[100, 200, 120, 210]]), at("ref:4", 2, [[100, 200, 120, 210]]), at("ref:9", 3, [[100, 200, 120, 210]])];
        expect(markersAt(markers, 2, 121, 205).map((m) => m.ref_key)).toEqual(["ref:3", "ref:4"]);
        expect(markersAt(markers, 2, 130, 205)).toEqual([]);
        expect(markersAt(markers, 1, 110, 205)).toEqual([]);
    });
});
