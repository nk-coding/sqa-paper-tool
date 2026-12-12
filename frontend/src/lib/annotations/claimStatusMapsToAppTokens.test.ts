import { describe, expect, it } from "vitest";
import { claimTone, statusCounts, verdictText } from "./status";
import { CLAIM_STATUSES } from "./types";

describe("claim status tones", () => {
    it("gives every status an app colour token, never a raw colour", () => {
        for (const s of CLAIM_STATUSES) {
            expect(claimTone(s).cssVar).toMatch(/^var\(--[a-z-]+\)$/);
            expect(claimTone(s).pill).not.toMatch(/#|rgb|red-|green-/);
        }
    });
    it("maps the verdicts onto the house tokens", () => {
        expect(claimTone("supported").cssVar).toBe("var(--house-in)");
        expect(claimTone("partial").cssVar).toBe("var(--accent-amber)");
        expect(claimTone("contradicted").cssVar).toBe("var(--destructive)");
        expect(claimTone("something-new")).toEqual(claimTone("unchecked"));
    });
    it("counts claims per status with zeros for the rest", () => {
        const counts = statusCounts([{ status: "supported" }, { status: "supported" }, { status: "partial" }]);
        expect(counts.supported).toBe(2);
        expect(counts.partial).toBe(1);
        expect(counts.contradicted).toBe(0);
    });
    it("reads the judge's explanation from whichever key carries it", () => {
        expect(verdictText({ reason: " fits " })).toBe("fits");
        expect(verdictText({ status: "x", explanation: "because" })).toBe("because");
        expect(verdictText(null)).toBe("");
    });
});
