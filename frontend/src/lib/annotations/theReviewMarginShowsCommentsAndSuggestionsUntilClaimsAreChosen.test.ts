// @vitest-environment node
import { describe, expect, it } from "vitest";
import { ALL_MARGIN_KINDS, DEFAULT_MARGIN_FILTER, reviewMargin, showsAll, toggledFilter } from "./margin";
import { marginEntries } from "./marginEntries";
import type { AnnotationData } from "./ranges";

const anchor = (file_id: string) => ({ file_id, state: "ok" });
const data = {
    threads: [{ id: "t1", anchor: anchor("f"), resolved_at: null }],
    claims: [{ id: "c1", anchor: anchor("f") }],
    suggestions: [{ id: "s1", anchor: anchor("f"), status: "pending" }],
} as unknown as AnnotationData;
const shown = () => marginEntries(data, "f", reviewMargin.filter, false).placed.map((e) => e.key);

describe("the review margin shows comments and suggestions until claims are chosen", () => {
    it("starts every project with comments and suggestions, not claims and their evidence", () => {
        expect(DEFAULT_MARGIN_FILTER).toEqual(["thread", "suggestion"]);
        reviewMargin.projectId = null;
        reviewMargin.bind("p-default");
        expect(reviewMargin.filter).toEqual(DEFAULT_MARGIN_FILTER);
        expect(shown()).toEqual(["t1", "s1"]);
    });

    it("toggles each kind on its own, in chip order, and never switches off the last one", () => {
        expect(toggledFilter(DEFAULT_MARGIN_FILTER, "claim")).toEqual(ALL_MARGIN_KINDS);
        expect(showsAll(toggledFilter(DEFAULT_MARGIN_FILTER, "claim"))).toBe(true);
        expect(toggledFilter(DEFAULT_MARGIN_FILTER, "thread")).toEqual(["suggestion"]);
        expect(toggledFilter(["suggestion"], "suggestion")).toEqual(["suggestion"]);
    });

    it("adds claims when a claim gets focus and keeps what was chosen", () => {
        reviewMargin.filter = ["suggestion"];
        reviewMargin.reveal("claim");
        expect(reviewMargin.filter).toEqual(["claim", "suggestion"]);
        reviewMargin.reveal("claim");
        expect(reviewMargin.filter).toEqual(["claim", "suggestion"]);
    });
});
