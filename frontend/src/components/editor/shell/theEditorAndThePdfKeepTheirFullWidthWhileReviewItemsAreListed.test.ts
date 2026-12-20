// Guard (ADR 11 §1, §5): comments, claims and suggestions are listed in the rail's Review panel, not in
// a column between the editor and the PDF, nor in a rail beside the PDF; the top bar has no toggle for
// them any more (the rail item is the toggle).
import { describe, expect, it } from "vitest";
import area from "./EditorArea.vue?raw";
import toolbar from "./EditorToolbar.vue?raw";
import pane from "../pdf/PdfPane.vue?raw";

describe("the editor and the PDF keep their full width while review items are listed", () => {
    it("has no review column beside the editor", () => {
        expect(area).not.toMatch(/ReviewMargin|review-margin|marginWidth/);
    });

    it("has no review rail beside the PDF, but marks the panel's items in the PDF while the panel is open", () => {
        expect(pane).not.toMatch(/ReviewMargin|pdf-review-rail|marginWidth/);
        expect(pane).toContain("const itemsShown = computed(() => !detached.value && reviewMargin.open);");
    });

    it("has no review toggle in the top bar", () => {
        expect(toolbar).not.toContain("ReviewToggle");
    });
});
