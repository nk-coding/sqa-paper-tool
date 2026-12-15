import { describe, expect, it } from "vitest";
import { answerUnflag, confirmUnflag, unflagRequest } from "./confidentialConfirm";

describe("un-flagging confidential asks first (ADR 3 §3)", () => {
    it("opens one question naming the paper or source and resolves with the answer", async () => {
        const asked = confirmUnflag("paper", "Attention");
        expect(unflagRequest.value?.kind).toBe("paper");
        expect(unflagRequest.value?.name).toBe("Attention");
        answerUnflag(true);
        expect(await asked).toBe(true);
        expect(unflagRequest.value).toBeNull();
    });

    it("answers no when closed, and the first answer wins over a late close", async () => {
        const asked = confirmUnflag("source", "Lab");
        answerUnflag(true);
        answerUnflag(false); // the dialog's deferred close after the action's click
        expect(await asked).toBe(true);
        const cancelled = confirmUnflag("source", "Lab");
        answerUnflag(false);
        expect(await cancelled).toBe(false);
    });

    it("a new question answers the open one with no", async () => {
        const first = confirmUnflag("paper", "A");
        const second = confirmUnflag("paper", "B");
        expect(await first).toBe(false);
        expect(unflagRequest.value?.name).toBe("B");
        answerUnflag(true);
        expect(await second).toBe(true);
    });
});
