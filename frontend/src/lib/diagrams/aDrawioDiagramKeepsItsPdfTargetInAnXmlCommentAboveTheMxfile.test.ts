import { describe, expect, it } from "vitest";
import { drawioTemplate, splitHeader, xmlCommentTarget } from "./drawio";
import { exportTargetEdit, exportTargetOf } from "./formats";

/** A `.drawio` file names its PDF in an XML comment of its header (docs/develop/drawio.md). */
describe("draw.io export target", () => {
    const body = "<mxfile>\n  <diagram id=\"p\"/>\n</mxfile>\n";

    it("reads the comment of the header, not one inside the diagram", () => {
        expect(xmlCommentTarget.read(`<!-- export:  fig/a.pdf  -->\n${body}`)).toBe("fig/a.pdf");
        expect(xmlCommentTarget.read(`<?xml version="1.0"?>\n<!-- note -->\n<!--export: b.pdf-->\n${body}`)).toBe("b.pdf");
        expect(xmlCommentTarget.read(`${body}<!-- export: c.pdf -->\n`)).toBeNull();
        expect(exportTargetOf(body, "figs/flow.drawio")).toEqual({ kind: "file", path: "figs/flow.pdf", declared: false });
        expect(exportTargetOf(`<!-- export: none -->\n${body}`, "flow.drawio")).toEqual({ kind: "none" });
    });

    it("replaces the comment, or adds it first, or after an XML declaration", () => {
        const declared = `<!-- export: a.pdf -->\n${body}`;
        expect(exportTargetEdit(declared, "x.drawio", "b.pdf")).toEqual({ from: 0, to: 22, text: "<!-- export: b.pdf -->" });
        expect(exportTargetEdit(body, "x.drawio", "b.pdf")).toEqual({ from: 0, to: 0, text: "<!-- export: b.pdf -->\n" });
        const decl = '<?xml version="1.0" encoding="UTF-8"?>';
        expect(xmlCommentTarget.edit(`${decl}\n${body}`, "b.pdf")).toEqual({ from: decl.length, to: decl.length, text: "\n<!-- export: b.pdf -->" });
    });

    it("starts a new diagram with the PDF beside it, and splits header from diagram", () => {
        const source = drawioTemplate("figs/arch.drawio");
        expect(exportTargetOf(source, "figs/arch.drawio")).toEqual({ kind: "file", path: "figs/arch.pdf", declared: true });
        const { header, body: diagram } = splitHeader(source);
        expect(header).toBe("<!-- export: figs/arch.pdf -->\n");
        expect(diagram.startsWith("<mxfile>")).toBe(true);
        expect(splitHeader(body)).toEqual({ header: "", body });
    });
});
