import { describe, expect, it } from "vitest";
import type { Entry } from "./entries";
import { restoreEntries, undoHistory, UNDO_GAP_MS } from "./history";

const entry = (key: string, text: string, id: string | null = null): Entry => ({ key, id, from: 0, to: 0, text, rel: null, dirty: false, created_at: "" });

describe("undo of tracked typing", () => {
    it("takes back a burst of keystrokes as one step and redoes it", () => {
        const h = undoHistory();
        h.remember([], 0);
        h.remember([entry("a", "x")], 100); // same burst: no new step
        h.remember([entry("a", "xy")], 100 + UNDO_GAP_MS + 1);
        expect(h.step([entry("a", "xyz")], true)?.map((e) => e.text)).toEqual(["xy"]);
        expect(h.step([entry("a", "xy")], true)).toEqual([]);
        expect(h.step([], true)).toBeNull();
        expect(h.step([], false)?.map((e) => e.text)).toEqual(["xy"]);
    });

    it("keeps the server id a change got meanwhile and makes a withdrawn one anew", () => {
        const snap = [entry("a", "old"), entry("b", "gone", "s-b")];
        const current = [entry("a", "newer", "s-a"), entry("c", "later", "s-c")];
        const out = restoreEntries(snap, current, (id) => id === "s-b");
        expect(out.entries.map((e) => [e.key, e.id, e.text, e.dirty])).toEqual([["a", "s-a", "old", true], ["b", null, "gone", true]]);
        expect(out.removed.map((e) => e.key)).toEqual(["c"]);
    });
});
