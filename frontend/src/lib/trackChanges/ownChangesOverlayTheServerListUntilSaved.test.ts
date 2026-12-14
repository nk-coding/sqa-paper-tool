import { describe, expect, it } from "vitest";
import type { Suggestion } from "@/lib/annotations/types";
import { authorTone, mergeLocal } from "./overlay";

const s = (id: string, replacement: string, created_by: string | null = "u1"): Suggestion => ({
    id, replacement, created_by, author_kind: "user", rationale: null, chat_id: null, status: "pending", created_at: "2026-12-14T10:00:00Z",
    anchor: { id: "", file_id: "f", path: "main.tex", start: 0, end: 0, quote: "", state: "ok", confidence: 1, rel_start: null, rel_end: null },
});

describe("own tracked changes over the server list", () => {
    it("replace the server's version, add unsaved ones and hide withdrawn ones", () => {
        const server = [s("a", "old"), s("b", "theirs", "u2"), s("c", "gone")];
        const merged = mergeLocal(server, [{ entries: [s("a", "newer"), s("local:1", "typing")], hidden: ["c"] }]);
        expect(merged.map((x) => [x.id, x.replacement])).toEqual([["a", "newer"], ["b", "theirs"], ["local:1", "typing"]]);
    });

    it("without layers the server list is returned as it is", () => {
        const server = [s("a", "x")];
        expect(mergeLocal(server, [])).toBe(server);
    });

    it("authors keep one colour and the agent has its own", () => {
        expect(authorTone(s("a", "x", "u1"))).toBe(authorTone(s("b", "y", "u1")));
        expect(authorTone({ author_kind: "agent", created_by: "u1" })).toBe(0);
        expect(authorTone(s("a", "x", "u1"))).toBeGreaterThan(0);
    });
});
