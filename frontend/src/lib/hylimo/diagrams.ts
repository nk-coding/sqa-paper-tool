/**
 * HyLiMo diagrams in a project (docs/develop/hylimo.md), the parts without HyLiMo itself: which
 * files they are, where they keep the export target (a `// export: …` header line, a SyncScript
 * comment; the mechanism is `lib/diagrams/exportTarget.ts`) and what a new one starts with.
 */
import { lineCommentTarget, pdfBeside, type DiagramFormat } from "@/lib/diagrams/exportTarget";
import { extension } from "@/lib/writing/tree";

export const HYLIMO_EXTENSION = "hyl";


export function isHylimoPath(path: string): boolean {
    return extension(path) === HYLIMO_EXTENSION;
}

/** The file name of a new diagram: `.hyl` added unless it is there. */
export function diagramFileName(name: string): string {
    const trimmed = name.trim();
    return isHylimoPath(trimmed) ? trimmed : `${trimmed}.${HYLIMO_EXTENSION}`;
}

/** What a new diagram starts with: its export line and a class to drag about. */
export function diagramTemplate(hylPath: string): string {
    return [
        `// export: ${pdfBeside(hylPath)}`,
        "classDiagram {",
        '    class("Paper") {',
        "        public {",
        "            title : string",
        "            cite(other : Paper)",
        "        }",
        "    }",
        "}",
        "",
    ].join("\n");
}

export const hylimoFormat: DiagramFormat = {
    id: "hylimo",
    extension: HYLIMO_EXTENSION,
    target: lineCommentTarget("//"),
    newFile: { name: diagramFileName, template: diagramTemplate },
};
