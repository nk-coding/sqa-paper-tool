import { describe, expect, it } from "vitest";
import { authorLabel } from "./display";

describe("annotation authors", () => {
    const me = { id: "u1", name: "Ada" };
    it("shows a user object's name, the signed-in user's own id as their name, other ids as the fallback", () => {
        expect(authorLabel({ id: "u2", display_name: "Bob" }, me, "member")).toBe("Bob");
        expect(authorLabel("u1", me, "member")).toBe("Ada");
        expect(authorLabel("u2", me, "member")).toBe("member");
        expect(authorLabel(null, null, "member")).toBe("member");
    });
});
