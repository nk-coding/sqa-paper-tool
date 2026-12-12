import { describe, expect, it } from "vitest";
import { liveTurn, pendingAsk, replayTurn, verdictsByNo } from "./reduce";

describe("a turn folded from its events", () => {
    it("streams text, tools and the check into one turn", () => {
        const { turn, effects } = replayTurn([
            { type: "session", chat_id: "c1", turn_id: "t1" },
            { type: "reasoning", delta: "think" },
            { type: "tool", id: "a", name: "search", status: "active", args: { query: "x" } },
            { type: "tool", id: "a", name: "search", status: "done", summary: "3 hits" },
            { type: "sources", sources: [] },
            { type: "text", delta: "Claim [Source 1]." },
            { type: "verify", status: "active", count: 1 },
            { type: "verify", status: "done", claims: [{ id: 1, sentence: "Claim", nos: [1], verdict: "partial" }] },
            { type: "done", turn_id: "t1", status: "done", answer: "Claim [Source 1]." },
        ], liveTurn("q"));
        expect(turn.id).toBe("t1");
        expect(turn.reasoning).toBe("think");
        expect(turn.steps).toHaveLength(1);
        expect(turn.steps[0]).toMatchObject({ kind: "tool", status: "done", summary: "3 hits", args: { query: "x" } });
        expect(turn.verification?.status).toBe("done");
        expect(verdictsByNo(turn).get(1)).toBe("partial");
        expect(effects.map((e) => e.type)).toEqual(["session", "sources"]);
    });

    it("drops the streamed text on discard and replaces it on answer_patch", () => {
        const { turn } = replayTurn([
            { type: "text", delta: "draft" },
            { type: "discard" },
            { type: "text", delta: "final" },
            { type: "answer_patch", text: "mended" },
        ]);
        expect(turn.answer).toBe("mended");
    });

    it("an error closes running steps and an ask leaves the turn waiting", () => {
        const err = replayTurn([
            { type: "tool", id: "a", name: "search", status: "active" },
            { type: "error", detail: "boom" },
        ]).turn;
        expect(err.status).toBe("error");
        expect(err.steps[0]).toMatchObject({ status: "error" });
        const asked = replayTurn([{ type: "ask_user", id: "q1", question: "Which?", options: ["A", "B"] }]).turn;
        expect(pendingAsk([asked])?.question).toBe("Which?");
    });
});
