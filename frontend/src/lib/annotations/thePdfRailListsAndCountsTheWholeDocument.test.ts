// @vitest-environment node
// Guard (ADR 5 §1, §3): in the PDF layout the rail lists the items of every file, not just the
// active one, under the same filters, and the review toggle counts what that rail shows.
import { describe, expect, it } from "vitest";
import { ALL_MARGIN_KINDS, countsFor, documentCounts } from "./margin";
import { documentEntries, marginEntries } from "./marginEntries";
import type { AnnotationData } from "./ranges";

const anchor = (file: string | null, state = "ok") => ({ id: `a-${file}-${state}`, file_id: file, path: file, start: 0, end: 1, quote: "x", state, confidence: 1, rel_start: null, rel_end: null });
const data = {
    threads: [
        { id: "t1", anchor: anchor("main"), resolved_at: null, comments: [] },
        { id: "t2", anchor: anchor("intro"), resolved_at: null, comments: [] },
        { id: "t3", anchor: anchor("intro"), resolved_at: "2026-12-16", comments: [] },
        { id: "t4", anchor: anchor("intro", "orphaned"), resolved_at: null, comments: [] },
    ],
    claims: [{ id: "c1", anchor: anchor("intro"), groups: [] }],
    suggestions: [{ id: "s1", anchor: anchor("main"), status: "pending" }, { id: "s2", anchor: anchor("main"), status: "accepted" }],
} as unknown as AnnotationData;

describe("the PDF rail's items", () => {
    it("are every file's, with the filters of the editor's margin", () => {
        const all = documentEntries(data, ALL_MARGIN_KINDS, false);
        expect(all.placed.map((e) => e.key).sort()).toEqual(["c1", "s1", "t1", "t2"]);
        expect(all.orphaned.map((e) => e.key)).toEqual(["t4"]);
        expect(documentEntries(data, ["thread"], true).placed.map((e) => e.key).sort()).toEqual(["t1", "t2", "t3"]);
        expect(marginEntries(data, "main", ALL_MARGIN_KINDS, false).placed.map((e) => e.key).sort()).toEqual(["s1", "t1"]);
    });

    it("are counted for the whole document, a file's for the editor", () => {
        expect(documentCounts(data)).toEqual({ comments: 3, claims: 1, suggestions: 1, pending: 4, total: 5 });
        expect(countsFor(data, "main")).toEqual({ comments: 1, claims: 0, suggestions: 1, pending: 2, total: 2 });
    });
});
