import { describe, expect, it } from "vitest";
import { pdfBeside } from "@/lib/diagrams/exportTarget";
import { exportTargetEdit, exportTargetOf } from "@/lib/diagrams/formats";
import { diagramFileName, diagramTemplate, isHylimoPath } from "./diagrams";

/** The export target of a HyLiMo diagram is the `// export:` line of its header (docs/develop/hylimo.md). */
describe("export target", () => {
    it("is the export line of the header", () => {
        const src = "// Architecture\n// export: figures/arch.pdf\nclassDiagram {}\n";
        expect(exportTargetOf(src, "diagrams/a.hyl")).toEqual({ kind: "file", path: "figures/arch.pdf", declared: true });
    });

    it("defaults to the PDF beside the source when the header has no export line", () => {
        expect(exportTargetOf("classDiagram {}\n", "figures/arch.hyl")).toEqual({ kind: "file", path: "figures/arch.pdf", declared: false });
        expect(pdfBeside("a.hyl")).toBe("a.pdf");
    });

    it("ignores an export line below the first line of code", () => {
        const src = "classDiagram {\n// export: elsewhere.pdf\n}\n";
        expect(exportTargetOf(src, "a.hyl")).toMatchObject({ path: "a.pdf", declared: false });
    });

    it("is off with `none` and invalid for a path the server or LaTeX would not take", () => {
        expect(exportTargetOf("// export: none\n", "a.hyl")).toEqual({ kind: "none" });
        expect(exportTargetOf("// export: ../out.pdf\n", "a.hyl")).toEqual({ kind: "invalid", value: "../out.pdf" });
        expect(exportTargetOf("// export: figures/arch.png\n", "a.hyl")).toEqual({ kind: "invalid", value: "figures/arch.png" });
    });

    it("is set by replacing the export line, or by adding one at the top", () => {
        const src = "// Title\n// export: old.pdf\nclassDiagram {}\n";
        const edit = exportTargetEdit(src, "a.hyl", " figures/new.pdf ")!;
        expect(src.slice(0, edit.from) + edit.text + src.slice(edit.to)).toBe("// Title\n// export: figures/new.pdf\nclassDiagram {}\n");
        expect(exportTargetEdit("classDiagram {}", "a.hyl", "x.pdf")).toEqual({ from: 0, to: 0, text: "// export: x.pdf\n" });
    });

    it("of a new diagram is written into its template, and its name ends in .hyl", () => {
        expect(diagramFileName("figures/arch")).toBe("figures/arch.hyl");
        expect(diagramFileName("arch.hyl")).toBe("arch.hyl");
        expect(isHylimoPath("A.HYL")).toBe(true);
        expect(exportTargetOf(diagramTemplate("figures/arch.hyl"), "figures/arch.hyl")).toEqual({ kind: "file", path: "figures/arch.pdf", declared: true });
    });
});
