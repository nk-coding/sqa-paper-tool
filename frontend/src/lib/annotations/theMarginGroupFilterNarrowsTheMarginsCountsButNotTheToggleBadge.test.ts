import { describe, expect, it } from "vitest";
import { countsFor } from "./margin";
import type { AnnotationData } from "./ranges";

/** The review margin's group filter shows only one group's claims: the margin's own counts ("All n",
 *  the kind chips) follow it, the editor toolbar's badge keeps counting the whole file. */
describe("the margin's group filter", () => {
    const anchor = { file_id: "f" };
    const data = {
        threads: [{ id: "t", anchor, resolved_at: null }],
        claims: [{ id: "a", anchor, group_id: "rq1" }, { id: "b", anchor, group_id: "rq2" }, { id: "c", anchor, group_id: null }],
        suggestions: [{ id: "s", anchor, status: "pending" }],
    } as unknown as AnnotationData;

    it("counts only the picked group's claims", () => {
        expect(countsFor(data, "f", "rq1")).toEqual({ comments: 0, claims: 1, suggestions: 0, pending: 0, total: 1 });
    });

    it("counts everything of the file without a group", () => {
        expect(countsFor(data, "f")).toEqual({ comments: 1, claims: 3, suggestions: 1, pending: 2, total: 5 });
    });
});
