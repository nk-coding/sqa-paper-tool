// Guard (ADR 3 §6): a verify/reject and a sign-off name the fingerprint the person saw, so the server
// can refuse (409 `moved`) a decision about text or a group that changed in the meantime.
import { afterEach, describe, expect, it, vi } from "vitest";
import { createAnnotationsApi } from "./api";

function capture() {
    const bodies: unknown[] = [];
    vi.stubGlobal("fetch", vi.fn(async (_url: string, init: RequestInit) => {
        bodies.push(JSON.parse(String(init.body)));
        return new Response("{}", { status: 200, headers: { "Content-Type": "application/json" } });
    }));
    return bodies;
}

describe("reviews and sign-offs carry what was seen", () => {
    afterEach(() => vi.unstubAllGlobals());
    const api = createAnnotationsApi({ projectId: "p", shareToken: null, guestName: { value: null } });

    it("sends the claim fingerprint with a verdict", async () => {
        const bodies = capture();
        await api.claims.review("c1", "verified", "fp-claim", "ok");
        expect(bodies).toEqual([{ state: "verified", note: "ok", fingerprint: "fp-claim" }]);
    });

    it("sends the group fingerprint with a sign-off", async () => {
        const bodies = capture();
        await api.groups.signOff("g1", "fine", "fp-group");
        expect(bodies).toEqual([{ note: "fine", fingerprint: "fp-group" }]);
    });
});
