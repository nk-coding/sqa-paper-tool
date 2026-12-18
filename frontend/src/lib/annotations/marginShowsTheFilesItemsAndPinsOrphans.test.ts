import { describe, expect, it } from "vitest";
import { ALL_MARGIN_KINDS } from "./margin";
import { filterShows, marginEntries } from "./marginEntries";
import type { AnnotationData } from "./ranges";

const anchor = (file_id: string, state = "ok") => ({ file_id, state });
const data = {
    threads: [
        { id: "t1", anchor: anchor("f"), resolved_at: null },
        { id: "t2", anchor: anchor("f"), resolved_at: "2026-12-01" },
        { id: "t3", anchor: anchor("f", "orphaned"), resolved_at: null },
    ],
    claims: [{ id: "c1", anchor: anchor("f", "fuzzy") }, { id: "c2", anchor: anchor("g") }],
    suggestions: [{ id: "s1", anchor: anchor("f"), status: "pending" }, { id: "s2", anchor: anchor("f"), status: "stale" }],
} as unknown as AnnotationData;
const keys = (r: { placed: { key: string }[]; orphaned: { key: string }[] }) => [r.placed.map((e) => e.key), r.orphaned.map((e) => e.key)];

describe("review margin entries", () => {
    it("shows open threads, claims and pending suggestions of the file; orphans apart", () => {
        expect(keys(marginEntries(data, "f", ALL_MARGIN_KINDS, false))).toEqual([["t1", "c1", "s1"], ["t3"]]);
    });

    it("shows resolved threads only on request and narrows by the filter chips", () => {
        expect(keys(marginEntries(data, "f", ["thread"], true))).toEqual([["t1", "t2"], ["t3"]]);
        expect(keys(marginEntries(data, "f", ["claim"], false))).toEqual([["c1"], []]);
        expect(keys(marginEntries(data, null, ALL_MARGIN_KINDS, false))).toEqual([[], []]);
    });

    it("knows whether the filter shows a kind", () => {
        expect(filterShows(ALL_MARGIN_KINDS, "claim")).toBe(true);
        expect(filterShows(["thread", "suggestion"], "suggestion")).toBe(true);
        expect(filterShows(["thread"], "claim")).toBe(false);
    });
});
