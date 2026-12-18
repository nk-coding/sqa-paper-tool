// @vitest-environment node
import { beforeEach, describe, expect, it } from "vitest";
import { ALL_MARGIN_KINDS, reviewMargin } from "./margin";
import { navPosition, orderedEntries, stepEntry, type NavSource } from "./marginNav";
import type { Anchor, Claim, Suggestion, Thread } from "./types";

const anchor = (start: number, state: Anchor["state"] = "ok", file = "f1"): Anchor => ({
    id: `a${start}`, file_id: file, path: "main.tex", start, end: start + 5, quote: "", state, confidence: 1, rel_start: null, rel_end: null,
});
const thread = (id: string, start: number, extra: Partial<Thread> = {}) => ({ id, anchor: anchor(start), resolved_at: null, comments: [], ...extra }) as unknown as Thread;
const claim = (id: string, a: Anchor) => ({ id, anchor: a }) as unknown as Claim;
const suggestion = (id: string, start: number) => ({ id, anchor: anchor(start), status: "pending" }) as unknown as Suggestion;

function source(live: Record<string, number> = {}): NavSource {
    return {
        focus: null,
        threads: [thread("t-late", 300), thread("t-early", 10), thread("t-done", 50, { resolved_at: "2026-12-01" })],
        claims: [claim("c-mid", anchor(120)), claim("c-orphan", anchor(5, "orphaned")), claim("c-other", anchor(1, "ok", "f2"))],
        suggestions: [suggestion("s-1", 200)],
        liveRange: (id) => (id in live ? { from: live[id], to: live[id] + 1 } : null),
    };
}

const keys = (src: NavSource) => orderedEntries(src, "f1").map((e) => e.key);

describe("margin navigation steps through shown items in document order", () => {
    beforeEach(() => {
        reviewMargin.filter = ALL_MARGIN_KINDS;
        reviewMargin.showResolved = false;
    });

    it("orders the file's items by position, without orphans, other files or resolved comments", () => {
        expect(keys(source())).toEqual(["t-early", "c-mid", "s-1", "t-late"]);
    });

    it("follows the live position of text that moved in the editor", () => {
        expect(keys(source({ "t-late": 0 }))).toEqual(["t-late", "t-early", "c-mid", "s-1"]);
    });

    it("lists only what the filter shows, resolved comments while they are shown", () => {
        reviewMargin.filter = ["thread"];
        expect(keys(source())).toEqual(["t-early", "t-late"]);
        reviewMargin.showResolved = true;
        expect(keys(source())).toEqual(["t-early", "t-done", "t-late"]);
    });

    it("steps forward and back, wraps at both ends and starts at an end without a selection", () => {
        const list = orderedEntries(source(), "f1");
        expect(stepEntry(list, null, 1)?.key).toBe("t-early");
        expect(stepEntry(list, null, -1)?.key).toBe("t-late");
        expect(stepEntry(list, "c-mid", 1)?.key).toBe("s-1");
        expect(stepEntry(list, "c-mid", -1)?.key).toBe("t-early");
        expect(stepEntry(list, "t-late", 1)?.key).toBe("t-early");
        expect(stepEntry(list, "t-early", -1)?.key).toBe("t-late");
        expect(stepEntry([], null, 1)).toBeNull();
    });

    it("counts the position of the selected item among the listed ones", () => {
        const list = orderedEntries(source(), "f1");
        expect(navPosition(list, "s-1")).toEqual({ n: 3, total: 4 });
        expect(navPosition(list, "c-orphan")).toEqual({ n: 0, total: 4 });
    });
});
