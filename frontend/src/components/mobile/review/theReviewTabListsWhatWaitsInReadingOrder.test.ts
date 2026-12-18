// @vitest-environment node
// Guard (ADR 7 §3): the phone's Review tab lists comments and suggestions by default (the margin's
// default filter), open ones only, in reading order (file, then place); lost passages last in their file.
import { describe, expect, it } from "vitest";
import type { AnnotationData } from "@/lib/annotations/ranges";
import { reviewRows } from "./reviewList";

const anchor = (file: string, start: number, state = "ok") => ({ id: `a-${file}-${start}`, file_id: file, path: file, start, end: start + 1, quote: "x", state, confidence: 1, rel_start: null, rel_end: null });
const data = {
    threads: [
        { id: "t-late", anchor: anchor("main", 90), resolved_at: null, comments: [] },
        { id: "t-early", anchor: anchor("main", 10), resolved_at: null, comments: [] },
        { id: "t-lost", anchor: anchor("intro", 0, "orphaned"), resolved_at: null, comments: [] },
        { id: "t-done", anchor: anchor("intro", 5), resolved_at: "2026-12-16", comments: [] },
        { id: "t-intro", anchor: anchor("intro", 40), resolved_at: null, comments: [] },
    ],
    claims: [{ id: "c1", anchor: anchor("main", 50), groups: [] }],
    suggestions: [{ id: "s1", anchor: anchor("main", 30), status: "pending" }],
} as unknown as AnnotationData;
const pathOf = (id: string | null) => `${id}.tex`;
const keys = (filter: "pending" | "claims" | "all", openOnly = true) => reviewRows(data, filter, openOnly, pathOf).map((e) => e.key);

describe("the Review tab's list", () => {
    it("shows open comments and suggestions by file and place, lost ones last in their file", () => {
        expect(keys("pending")).toEqual(["t-intro", "t-lost", "t-early", "s1", "t-late"]);
    });

    it("narrows to claims, widens to all, and shows resolved threads once open-only is off", () => {
        expect(keys("claims")).toEqual(["c1"]);
        expect(keys("all")).toEqual(["t-intro", "t-lost", "t-early", "s1", "c1", "t-late"]);
        expect(keys("pending", false)).toContain("t-done");
    });
});
