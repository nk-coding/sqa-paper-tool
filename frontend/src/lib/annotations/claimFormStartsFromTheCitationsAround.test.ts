import { describe, expect, it } from "vitest";
import { claimFormDefaults, claimKindOf, parseKeys } from "./scan";

describe("claim form defaults", () => {
    it("prefills the keys found in the selection", () => {
        expect(claimFormDefaults({ cite_keys: ["kaplan", "hoffmann"], source: "selection" }))
            .toEqual({ keys: "kaplan, hoffmann", offerSentence: false });
    });
    it("offers the whole sentence when the cite is only around the selection", () => {
        expect(claimFormDefaults({ cite_keys: ["k"], source: "sentence" }).offerSentence).toBe(true);
    });
    it("cites nothing without cites or without an answer", () => {
        expect(claimFormDefaults({ cite_keys: [], source: null })).toEqual({ keys: "", offerSentence: false });
        expect(claimFormDefaults(null)).toEqual({ keys: "", offerSentence: false });
    });
    it("needs no kind of its own: keys make a citation claim, none a free one, unknown is left to the server", () => {
        expect(claimKindOf("kaplan, hoffmann")).toEqual({ kind: "citation", keys: ["kaplan", "hoffmann"] });
        expect(claimKindOf(" ")).toEqual({ kind: "free" });
        expect(claimKindOf(null)).toEqual({});
    });
    it("reads typed keys: commas, spaces, duplicates", () => {
        expect(parseKeys(" kaplan, hoffmann;kaplan  smith ,, ")).toEqual(["kaplan", "hoffmann", "smith"]);
        expect(parseKeys("")).toEqual([]);
    });
});
