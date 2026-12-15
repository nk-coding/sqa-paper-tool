import { describe, expect, it } from "vitest";
import { groupedRows, groupOrder, headerId, stepThrough, UNGROUPED } from "./groups";
import type { Claim, GroupProgress, ValidationGroup, VerifyItem } from "./types";

const progress = { total: 0, verified: 0 } as GroupProgress;
const group = (id: string): ValidationGroup => ({
    id, name: id, description: "", position: 0, created_via: "user", created_at: "", progress,
    signoff: { status: "none", note: "", by: null, at: null }, fingerprint: "fp",
});
const anchor = { file_id: "f", start: 0, end: 1, quote: "q", state: "ok" } as Claim["anchor"];
const claim = (id: string, groupId: string | null) => ({ id, type: "claim", group_id: groupId, anchor, context: null }) as unknown as VerifyItem;

// Reading order interleaves the groups: rq2's claim sits between rq1's.
const groups = [group("rq1"), group("rq2")];
const reading = [claim("a1", "rq1"), claim("b1", "rq2"), claim("a2", "rq1"), claim("u", null), claim("b2", "rq2")];

describe("the Verify queue group by group", () => {
    const order = groupOrder(reading, groups);

    it("walks and counts in the order of the rows on screen, not in reading order", () => {
        expect(order.map((i) => i.id)).toEqual(["a1", "a2", "b1", "b2", "u"]);
        const none = () => false;
        expect(stepThrough(order, "a2", 1, none)).toBe("b1"); // from rq1's last claim on to rq2, not back
        expect(stepThrough(order, "b1", -1, none)).toBe("a2");
        expect(stepThrough(order, "u", 1, none)).toBe("a1");
    });

    it("skips folded groups, unless nothing else is left", () => {
        const folded = (i: VerifyItem) => (i as Claim).group_id === "rq2";
        expect(stepThrough(order, "a2", 1, folded)).toBe("u");
        expect(stepThrough(order, "u", -1, folded)).toBe("a2");
        expect(stepThrough(order, "b1", 1, folded)).toBe("u"); // the current item may sit in a folded group
        expect(stepThrough(order, "a1", 1, () => true)).toBe("a2");
    });

    it("shows only the group the switch filters to", () => {
        const rq2 = reading.filter((i) => (i as Claim).group_id === "rq2");
        const rows = groupedRows(rq2, groups, new Set(), "rq2");
        expect(rows.map((r) => r.id)).toEqual([headerId("rq2"), "b1", "b2"]);
        expect(groupedRows([], groups, new Set(), "rq1").map((r) => r.id)).toEqual([headerId("rq1")]);
        const ungrouped = groupedRows([claim("u", null)], groups, new Set(), UNGROUPED);
        expect(ungrouped.map((r) => r.id)).toEqual([headerId(null), "u"]);
        expect(groupedRows(reading, groups, new Set()).filter((r) => r.kind === "group").length).toBe(3);
    });
});
