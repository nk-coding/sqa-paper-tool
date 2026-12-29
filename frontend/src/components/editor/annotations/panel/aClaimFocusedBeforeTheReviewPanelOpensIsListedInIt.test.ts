import { describe, expect, it } from "vitest";
import { reviewMargin } from "@/lib/annotations/margin";
import { fakeReviewPanel } from "./fakeReviewPanel";

/**
 * A link to a claim (`?claim=`, a notification, "open in the editor" of the Claims area) focuses it and
 * then opens the Review panel. The panel lists no claims by default and only followed a focus that came
 * while it was there, so it opened with "Nothing to review here".
 */
describe("the Review panel, opened by a link to a claim", () => {
    it("shows the claims, with the linked one among them", () => {
        const { panel, stop } = fakeReviewPanel({ claims: ["c1"], focus: { kind: "claim", id: "c1" } });
        expect(reviewMargin.filter).toContain("claim");
        expect(panel.sorted.value.rows.map((r) => r.key)).toContain("c1");
        stop();
    });

    it("keeps claims out of the list when none is focused", () => {
        const { panel, stop } = fakeReviewPanel({ claims: ["c1"] });
        expect(panel.sorted.value.rows.map((r) => r.key)).not.toContain("c1");
        stop();
    });
});
