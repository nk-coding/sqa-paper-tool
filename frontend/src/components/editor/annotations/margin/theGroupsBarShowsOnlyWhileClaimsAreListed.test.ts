// Guard: validation groups filter claims only, so the margin's groups bar ("All groups") shows only
// while the claims chip is on; picking a group still turns that chip on.
import { describe, expect, it } from "vitest";
import source from "./MarginGroupFilter.vue?raw";

describe("MarginGroupFilter", () => {
    it("renders only while claims are in the margin's filter", () => {
        const bar = source.split("<").find((t) => t.includes("data-margin-groups")) ?? "";
        expect(bar).toMatch(/v-if="groups\.length && reviewMargin\.filter\.includes\('claim'\)"/);
    });

    it("shows the claims when a group is picked", () => {
        expect(source).toMatch(/if \(id\) reviewMargin\.reveal\("claim"\)/);
    });
});
