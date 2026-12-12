import { describe, expect, it } from "vitest";
import { MAX_TOKENS, wordDiff } from "./diff";
import { groupSuggestions, suggestionIdFromHref } from "./display";
import type { Suggestion } from "./types";

describe("wordDiff", () => {
    it("keeps shared words and marks the changed ones", () => {
        const ops = wordDiff("the quick fox", "the slow fox");
        expect(ops).toEqual([{ op: "same", text: "the " }, { op: "del", text: "quick" }, { op: "ins", text: "slow" }, { op: "same", text: " fox" }]);
    });
    it("rebuilds both texts", () => {
        const ops = wordDiff("a b c d", "a x c d e");
        expect(ops.filter((o) => o.op !== "ins").map((o) => o.text).join("")).toBe("a b c d");
        expect(ops.filter((o) => o.op !== "del").map((o) => o.text).join("")).toBe("a x c d e");
    });
    it("falls back to replace-all for long texts", () => {
        const long = "w ".repeat(MAX_TOKENS);
        expect(wordDiff(long, "x").map((o) => o.op)).toEqual(["del", "ins"]);
    });
});

describe("suggestion links and groups", () => {
    const id = "0f8fad5b-d9cb-469f-a165-70867728950e";
    it("finds the suggestion an answer link points to", () => {
        expect(suggestionIdFromHref(`#suggestion:${id}`)).toBe(id);
        expect(suggestionIdFromHref(`/w/p/suggestions/${id.toUpperCase()}`)).toBe(id);
        expect(suggestionIdFromHref("https://arxiv.org/abs/1706.03762")).toBeNull();
    });
    it("groups by chat turn, oldest first", () => {
        const s = (sid: string, at: string, chat: string | null, turn?: string) =>
            ({ id: sid, created_at: at, chat_id: chat, turn_id: turn, author_kind: chat ? "agent" : "user", created_by: "u1" }) as Suggestion;
        const groups = groupSuggestions([s("3", "03", "c", "t2"), s("1", "01", "c", "t1"), s("2", "02", "c", "t1"), s("4", "04", null)]);
        expect(groups.map((g) => [g.key, g.items.map((x) => x.id)])).toEqual([
            ["chat:c:t1", ["1", "2"]], ["chat:c:t2", ["3"]], ["user:u1", ["4"]],
        ]);
    });
});
