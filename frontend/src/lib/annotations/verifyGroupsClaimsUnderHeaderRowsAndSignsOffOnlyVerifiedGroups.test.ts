import { describe, expect, it } from "vitest";
import { blockingMembers, canSignOff, groupedRows, headerId, inScope, progressPct, signoffLook, stepPosition, UNGROUPED } from "./groups";
import { ALL_MARGIN_KINDS } from "./margin";
import { marginEntries } from "./marginEntries";
import { keyAction } from "./review";
import type { Claim, GroupProgress, ValidationGroup, VerifyItem } from "./types";

const progress = (verified: number, total: number): GroupProgress => ({
    total, verified, unverified: total - verified, rejected: 0, changed: 0, orphaned: 0, supports: 0, partly: 0, does_not_support: 0, cannot_judge: 0, pending: total, unsupported: 0,
});

const group = (id: string, verified = 0, total = 0): ValidationGroup => ({
    id, name: id.toUpperCase(), description: "", position: 0, created_via: "user", created_at: "", progress: progress(verified, total),
    signoff: { status: "none", note: "", by: null, at: null }, fingerprint: "fp",
});

const anchor = { file_id: "f", start: 0, end: 1, quote: "q", state: "ok" } as Claim["anchor"];
const claim = (id: string, groupId: string | null, status: "unverified" | "verified" = "unverified"): VerifyItem => ({
    id, type: "claim", context: null, group_id: groupId, anchor, kind: "free", cite_keys: [], status: "unchecked", verdict: null, note: "", evidence: [],
    updated_at: "", review: { state: status === "verified" ? "verified" : "unverified", status, note: "", by: null, at: null },
}) as VerifyItem;
const statement = (id: string): VerifyItem => ({ id, type: "statement", context: null, anchor, sentence: "s", written_via: "token", note: "", set_by: null, created_at: "" });

describe("validation groups in the Verify mode", () => {
    const groups = [group("rq1"), group("threats")];
    const items = [claim("a", "rq1"), claim("b", null), claim("c", "threats"), statement("s"), claim("d", "gone")];

    it("puts header rows over each group's items in the groups' order, ungrouped last", () => {
        const rows = groupedRows(items, groups, new Set());
        expect(rows.map((r) => r.id)).toEqual([headerId("rq1"), "a", headerId("threats"), "c", headerId(null), "b", "s", "d"]);
        const ungrouped = rows.find((r) => r.id === headerId(null));
        expect(ungrouped?.kind === "group" && ungrouped.count).toBe(3); // a deleted group's claim counts as ungrouped
    });

    it("folds a group to its header row and keeps empty groups listed", () => {
        const rows = groupedRows([claim("a", "rq1")], groups, new Set([headerId("rq1")]));
        expect(rows.map((r) => r.id)).toEqual([headerId("rq1"), headerId("threats")]);
        expect(rows[0].kind === "group" && rows[0].collapsed).toBe(true);
    });

    it("switches between all, one group and the ungrouped items (statements are never in a group)", () => {
        expect(items.filter((i) => inScope(i, "all")).length).toBe(5);
        expect(items.filter((i) => inScope(i, "rq1")).map((i) => i.id)).toEqual(["a"]);
        expect(items.filter((i) => inScope(i, UNGROUPED)).map((i) => i.id)).toEqual(["b", "s"]);
    });

    it("maps G to moving the claim to a group", () => {
        expect(keyAction({ key: "g", ctrlKey: false, metaKey: false, altKey: false })).toBe("group");
        expect(keyAction({ key: "g", ctrlKey: true, metaKey: false, altKey: false })).toBeNull();
    });

    it("signs off only a group with claims that are all verified, and names the ones that block it", () => {
        expect(canSignOff(group("x", 0, 0))).toBe(false);
        expect(canSignOff(group("x", 1, 2))).toBe(false);
        expect(canSignOff(group("x", 2, 2))).toBe(true);
        const claims = [claim("a", "rq1", "verified"), claim("b", "rq1"), claim("c", "threats")] as Claim[];
        expect(blockingMembers(claims, "rq1").map((c) => c.id)).toEqual(["b"]);
        expect(progressPct(progress(1, 3))).toBe(33);
    });

    it("looks signed like verified and changed like changed, and moves groups within their order", () => {
        expect(signoffLook("signed").pill).toContain("house-in");
        expect(signoffLook("changed").pill).toContain("accent-blue");
        expect(stepPosition(groups, "threats", -1)).toBe(0);
        expect(stepPosition(groups, "threats", 1)).toBeNull();
    });

    it("narrows the review margin to one group's claims", () => {
        const data = { threads: [{ id: "t", anchor, resolved_at: null }], claims: items.filter((i) => i.type === "claim") as Claim[], suggestions: [] };
        const all = marginEntries(data as never, "f", ALL_MARGIN_KINDS, false);
        const rq1 = marginEntries(data as never, "f", ALL_MARGIN_KINDS, false, "rq1");
        expect(all.placed.map((e) => e.key)).toEqual(["t", "a", "b", "c", "d"]);
        expect(rq1.placed.map((e) => e.key)).toEqual(["a"]);
    });
});
