import { describe, expect, it } from "vitest";
import { authorShort, itemAddress, paperTitle } from "./paper";

describe("paper helpers", () => {
    it("shortens author lists the way citations do", () => {
        expect(authorShort([])).toBe("");
        expect(authorShort([{ name: "Ada Lovelace" }])).toBe("Lovelace");
        expect(authorShort([{ name: "Ada Lovelace" }, { name: "Alan Turing" }])).toBe("Lovelace & Turing");
        expect(authorShort([{ name: "A B" }, { name: "C D" }, { name: "E F" }])).toBe("B et al.");
    });

    it("falls back to the ref when a paper has no title yet", () => {
        expect(paperTitle({ title: null, ref: "arxiv:2401.01234" })).toBe("arxiv:2401.01234");
    });

    it("builds the agent address ref#key", () => {
        expect(itemAddress("arxiv:2401.01234", "fig:3")).toBe("arxiv:2401.01234#fig:3");
    });
});
