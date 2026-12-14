import { describe, expect, it } from "vitest";
import { trackState } from "./mode";

describe("track changes mode", () => {
    it("editors switch it themselves and type directly while it is off", () => {
        expect(trackState({ role: "editor", guest: false, project: false, personal: false })).toMatchObject({ on: false, direct: true, writable: true, forced: null });
        expect(trackState({ role: "owner", guest: false, project: false, personal: true })).toMatchObject({ on: true, direct: false, writable: true, forced: null });
    });

    it("the project setting forces it on for everyone", () => {
        expect(trackState({ role: "owner", guest: false, project: true, personal: false })).toMatchObject({ on: true, direct: false, forced: "project" });
    });

    it("commenters always track and can type that way", () => {
        expect(trackState({ role: "commenter", guest: false, project: false, personal: false })).toMatchObject({ on: true, writable: true, forced: "role" });
    });

    it("viewers and guests never type tracked, and a guest editor stops typing when everyone tracks", () => {
        expect(trackState({ role: "viewer", guest: false, project: false, personal: true }).writable).toBe(false);
        expect(trackState({ role: "commenter", guest: true, project: false, personal: true }).writable).toBe(false);
        expect(trackState({ role: "editor", guest: true, project: false, personal: true })).toMatchObject({ direct: true, writable: true });
        expect(trackState({ role: "editor", guest: true, project: true, personal: false })).toMatchObject({ direct: false, writable: false });
    });
});
