import { afterEach, describe, expect, it } from "vitest";
import { i18n } from "@/i18n";
import { ApiError, errorText } from "@/lib/api";

/** ADR 3 §10: a 429 from a share link's hourly quota or a member's model-call limit is shown in the
 *  UI language, with the minutes from Retry-After; other errors keep the server's detail. */
describe("quota refusals say whose allowance ran out and when to try again", () => {
    afterEach(() => {
        i18n.global.locale.value = "de";
    });

    it("names the share link's allowance and rounds Retry-After up to minutes", () => {
        i18n.global.locale.value = "en";
        const text = errorText(new ApiError(429, "This share link's compiles: …", "link_quota_exceeded", 61));
        expect(text).toContain("share link");
        expect(text).toContain("2 min");
    });

    it("names the member's own allowance, in German too", () => {
        const text = errorText(new ApiError(429, "…", "model_rate_limited", 3600));
        expect(text).toContain("Kontingent");
        expect(text).toContain("60 Min.");
    });

    it("keeps the server's detail for other errors", () => {
        expect(errorText(new ApiError(429, "too many streams", "too_many_streams"))).toBe("too many streams");
    });
});
