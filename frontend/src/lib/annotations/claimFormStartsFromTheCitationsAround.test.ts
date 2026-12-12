import { describe, expect, it } from "vitest";
import { claimFormDefaults, parseKeys } from "./scan";

describe("claim form defaults", () => {
    it("prefills a citation claim with the keys found in the selection", () => {
        expect(claimFormDefaults({ kind: "citation", cite_keys: ["kaplan", "hoffmann"], source: "selection" }))
            .toEqual({ kind: "citation", keys: "kaplan, hoffmann", offerSentence: false });
    });
    it("offers the whole sentence when the cite is only around the selection", () => {
        expect(claimFormDefaults({ kind: "citation", cite_keys: ["k"], source: "sentence" }).offerSentence).toBe(true);
    });
    it("stays a free claim without cites or without an answer", () => {
        expect(claimFormDefaults({ kind: "free", cite_keys: [], source: null })).toEqual({ kind: "free", keys: "", offerSentence: false });
        expect(claimFormDefaults(null).kind).toBe("free");
    });
    it("reads typed keys: commas, spaces, duplicates", () => {
        expect(parseKeys(" kaplan, hoffmann;kaplan  smith ,, ")).toEqual(["kaplan", "hoffmann", "smith"]);
        expect(parseKeys("")).toEqual([]);
    });
});
