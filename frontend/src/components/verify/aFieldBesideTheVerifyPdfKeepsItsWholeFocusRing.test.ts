// Guard: beside the PDF, the Claims area's details (the reject note among them) scroll in a box of
// their own. A scroll box clips what is drawn outside it, so it keeps room for a field's 3 px focus
// ring (the box reaches into the padding around it: -m-1 … p-1); flush, the ring was cut at its edges.
import { describe, expect, it } from "vitest";
import verify from "@/views/project/VerifyView.vue?raw";

describe("the Claims area's details beside the PDF", () => {
    it("scroll in a box that leaves room for a focused field's ring", () => {
        const box = verify.split("\n").find((l) => l.includes("data-verify-details"));
        expect(box).toMatch(/'-m-1 max-h-\[40%\] overflow-auto p-1'/);
    });
});
