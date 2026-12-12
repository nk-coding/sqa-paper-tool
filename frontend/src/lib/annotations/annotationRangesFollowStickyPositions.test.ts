import { describe, expect, it } from "vitest";
import { anchorRange, groupByLine, pickAt, placementsFor, revealRange, type Placed } from "./ranges";
import type { Anchor, Claim, Suggestion, Thread } from "./types";

const anchor = (over: Partial<Anchor> = {}): Anchor => ({
    id: "a", file_id: "f1", path: "main.tex", start: 10, end: 20, quote: "q", state: "ok", confidence: 1,
    rel_start: null, rel_end: null, ...over,
});
const none = () => null;

describe("anchorRange", () => {
    it("uses decoded sticky positions when they resolve", () => {
        const decode = (b64: string) => ({ S: 12, E: 25 })[b64] ?? null;
        expect(anchorRange(anchor({ rel_start: "S", rel_end: "E" }), decode, 100)).toEqual({ from: 12, to: 25 });
    });
    it("falls back to start/end when a sticky position does not decode", () => {
        expect(anchorRange(anchor({ rel_start: "S", rel_end: "E" }), none, 100)).toEqual({ from: 10, to: 20 });
    });
    it("clamps to the document and never inverts", () => {
        expect(anchorRange(anchor({ start: 90, end: 120 }), none, 50)).toEqual({ from: 50, to: 50 });
        expect(anchorRange(anchor({ start: 30, end: 5 }), none, 50)).toEqual({ from: 30, to: 30 });
    });
    it("has no range for orphaned anchors", () => {
        expect(anchorRange(anchor({ state: "orphaned" }), none, 100)).toBeNull();
    });
});

describe("placementsFor", () => {
    const thread = (id: string, a: Anchor, resolved: string | null = null) =>
        ({ id, anchor: a, resolved_at: resolved, comments: [] }) as unknown as Thread;
    const claim = (id: string, a: Anchor) => ({ id, anchor: a, status: "partial" }) as unknown as Claim;
    const sug = (id: string, a: Anchor, status = "pending") => ({ id, anchor: a, status, replacement: "X" }) as unknown as Suggestion;

    it("keeps open threads, claims and pending suggestions of the file, in order", () => {
        const placed = placementsFor("f1", {
            threads: [thread("t1", anchor({ start: 30, end: 40 })), thread("t2", anchor(), "2026-01-01"), thread("t3", anchor({ file_id: "f2" }))],
            claims: [claim("c1", anchor({ start: 5, end: 8 }))],
            suggestions: [sug("s1", anchor({ start: 50, end: 50 })), sug("s2", anchor(), "accepted")],
        }, none, 100);
        expect(placed.map((p) => [p.kind, p.id, p.from])).toEqual([["claim", "c1", 5], ["thread", "t1", 30], ["suggestion", "s1", 50]]);
        expect(placed[0].status).toBe("partial");
        expect(placed[2].replacement).toBe("X");
    });
});

describe("picking and gutter grouping", () => {
    const placed: Placed[] = [
        { kind: "claim", id: "wide", from: 0, to: 50 },
        { kind: "thread", id: "tight", from: 10, to: 15 },
        { kind: "suggestion", id: "ins", from: 60, to: 60 },
        { kind: "thread", id: "empty", from: 70, to: 70 },
    ];
    it("prefers the tightest annotation under the click", () => {
        expect(pickAt(placed, 12).map((p) => p.id)).toEqual(["tight", "wide"]);
        expect(pickAt(placed, 60).map((p) => p.id)).toEqual(["ins"]);
        expect(pickAt(placed, 70)).toEqual([]);
    });
    it("groups by the line an annotation starts on", () => {
        const lines = groupByLine(placed, (pos) => Math.floor(pos / 40) * 40);
        expect([...lines.keys()]).toEqual([0, 40]);
        expect(lines.get(40)!.map((p) => p.id)).toEqual(["ins", "empty"]);
    });
    it("reveals the live range when the editor knows it", () => {
        expect(revealRange(anchor(), { from: 1, to: 2 })).toEqual({ from: 1, to: 2 });
        expect(revealRange(anchor(), null)).toEqual({ from: 10, to: 20 });
    });
});
