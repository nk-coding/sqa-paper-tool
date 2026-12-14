// @vitest-environment node
import { describe, expect, it } from "vitest";
import { DiagramEngine } from "@hylimo/diagram";
import { diagramTemplate } from "@/lib/hylimo/diagrams";
import { renderPdf } from "./render";

/**
 * The real engine and renderer, as the export worker runs them: the template a new diagram starts
 * with draws without errors and comes out as a PDF; a broken source gives its errors and no file.
 */
describe("diagram PDF export", () => {
    const engine = new DiagramEngine([], 1_000_000);

    it("renders the new-diagram template to a one-page PDF", async () => {
        const { pdf, errors } = await renderPdf(engine, diagramTemplate("figures/arch.hyl"));
        expect(errors).toEqual([]);
        const head = new TextDecoder().decode(pdf!.slice(0, 8));
        expect(head.startsWith("%PDF-")).toBe(true);
        expect(new TextDecoder("latin1").decode(pdf!)).toMatch(/\/Type \/Page\b/);
    }, 60_000);

    it("gives the errors and no PDF for a source that does not parse", async () => {
        const { pdf, errors } = await renderPdf(engine, "classDiagram {\n    class(\"A\" {\n");
        expect(pdf).toBeNull();
        expect(errors.length).toBeGreaterThan(0);
    }, 60_000);
});
