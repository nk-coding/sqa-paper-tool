/**
 * The diagram languages a project knows (docs/develop/diagrams.md). A new one adds its
 * `DiagramFormat` here and its renderer in `components/editor/diagrams/export.ts`; the export bar,
 * the automatic export and the shell's sweep then serve it without further changes.
 */
import { extension } from "@/lib/writing/tree";
import { hylimoFormat } from "@/lib/hylimo/diagrams";
import { drawioFormat } from "./drawio";
import { resolveExportTarget, type DiagramFormat, type ExportTarget, type TextEdit } from "./exportTarget";

export const DIAGRAM_FORMATS: readonly DiagramFormat[] = [hylimoFormat, drawioFormat];

export function diagramFormatOf(path: string): DiagramFormat | null {
    const ext = extension(path);
    return DIAGRAM_FORMATS.find((f) => f.extension === ext) ?? null;
}

export function diagramFormatById(id: string): DiagramFormat | null {
    return DIAGRAM_FORMATS.find((f) => f.id === id) ?? null;
}

export function isDiagramPath(path: string): boolean {
    return diagramFormatOf(path) !== null;
}

/** Where the diagram at `path` writes its PDF, read from its source; not a diagram: no export. */
export function exportTargetOf(source: string, path: string): ExportTarget {
    const format = diagramFormatOf(path);
    return format ? resolveExportTarget(format.target.read(source), path) : { kind: "none" };
}

/** The edit that makes the diagram at `path` declare `target`; null when `path` is no diagram. */
export function exportTargetEdit(source: string, path: string, target: string): TextEdit | null {
    return diagramFormatOf(path)?.target.edit(source, target) ?? null;
}
