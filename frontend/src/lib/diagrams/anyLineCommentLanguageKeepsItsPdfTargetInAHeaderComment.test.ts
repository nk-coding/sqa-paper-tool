import { describe, expect, it } from "vitest";
import { lineCommentTarget, pdfBeside, resolveExportTarget } from "./exportTarget";

/**
 * The export-target mechanism is not HyLiMo's: any diagram language with line comments keeps its
 * target the same way (docs/develop/diagrams.md), and the path rules are the same for every format.
 */
describe("line-comment export target", () => {
    const percent = lineCommentTarget("%");

    it("reads the export line of a header in that comment syntax, not one of another", () => {
        expect(percent.read("% Title\n%export:  fig/a.pdf \nbody\n")).toBe("fig/a.pdf");
        expect(percent.read("// export: fig/a.pdf\n")).toBeNull();
        expect(percent.read("body\n% export: fig/a.pdf\n")).toBeNull();
    });

    it("writes the line in that syntax", () => {
        expect(percent.edit("body", "x.pdf")).toEqual({ from: 0, to: 0, text: "% export: x.pdf\n" });
    });

    it("resolves a declaration the same way for every format", () => {
        expect(resolveExportTarget(null, "figs/flow.drawio")).toEqual({ kind: "file", path: "figs/flow.pdf", declared: false });
        expect(resolveExportTarget("NONE", "a.hyl")).toEqual({ kind: "none" });
        expect(resolveExportTarget("a.svg", "a.hyl")).toEqual({ kind: "invalid", value: "a.svg" });
        expect(pdfBeside("Makefile")).toBe("Makefile.pdf");
    });
});
