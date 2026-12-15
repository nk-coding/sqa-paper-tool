import { describe, expect, it } from "vitest";
import { suggestionHoverMd, type HoverContext } from "@/lib/annotations/hoverCard";
import type { Suggestion } from "@/lib/annotations/types";

/**
 * ADR 3 §12: share-link guests get the project agent's replacement only once a member accepted it.
 * Until then the server sends `replacement: null` with `replacement_withheld`; the hover says the new
 * text comes after acceptance instead of drawing the passage as deleted.
 */
const ctx: HoverContext = { t: (key) => key.split(".").pop() ?? key, date: () => "today", me: null };
const suggestion = (over: Partial<Suggestion> = {}) => ({
    id: "s1", anchor: { quote: "the quick fox" }, replacement: "", replacement_withheld: true, rationale: null,
    author_kind: "agent", chat_id: "c1", created_by: null, status: "pending", created_at: "2026-12-02T08:00:00Z", ...over,
}) as unknown as Suggestion;

describe("a withheld agent replacement", () => {
    it("is announced, not drawn as deleting the passage", () => {
        const md = suggestionHoverMd(suggestion(), ctx, false);
        expect(md).toContain("withheld");
        expect(md).not.toContain("~~");
    });

    it("shows the change once it is not withheld", () => {
        const md = suggestionHoverMd(suggestion({ replacement: "the slow fox", replacement_withheld: false }), ctx, false);
        expect(md).toContain("slow");
    });
});
