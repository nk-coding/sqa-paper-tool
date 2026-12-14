/**
 * HyLiMo diagrams in a project (docs/develop/hylimo.md), the parts without HyLiMo itself: which
 * files are diagrams, where each one's PDF goes, the template of a new one, and whether a PDF is
 * older than its source. Pure and cheap: the shell imports this, the HyLiMo engine stays in its
 * lazy chunk.
 *
 * **The export target lives in the diagram's own text**, as a header line
 * `// export: figures/architecture.pdf` (a SyncScript comment, so HyLiMo ignores it). It travels
 * with the file through renames, copies, zips and git, agents set it with the ordinary file tools,
 * and two people editing the field at once merge like any other line. Without the line the PDF goes
 * next to the source (`figures/arch.hyl` → `figures/arch.pdf`); `// export: none` turns the export
 * off. Paths are project-relative, the way `\includegraphics` in the main file reads them.
 */
import { extension, isValidPath } from "@/lib/writing/tree";
import type { EditorFile } from "@/lib/writing/types";

export const HYLIMO_EXTENSION = "hyl";
/** The value of the header line that turns the export off. */
export const NO_EXPORT = "none";

const EXPORT_LINE = /^[ \t]*\/\/[ \t]*export:[ \t]*(.*?)[ \t]*$/i;
const COMMENT_OR_BLANK = /^[ \t]*(\/\/.*)?$/;

export type ExportTarget =
    | { kind: "file"; path: string; declared: boolean }
    | { kind: "none" }
    | { kind: "invalid"; value: string };

export function isHylimoPath(path: string): boolean {
    return extension(path) === HYLIMO_EXTENSION;
}

/** The PDF beside the source: same folder, same name, `.pdf`. */
export function defaultExportTarget(hylPath: string): string {
    return isHylimoPath(hylPath) ? `${hylPath.slice(0, -HYLIMO_EXTENSION.length)}pdf` : `${hylPath}.pdf`;
}

/** A target the server takes as a path and LaTeX as a figure: a valid project path ending in `.pdf`. */
export function isValidExportTarget(path: string): boolean {
    return isValidPath(path) && extension(path) === "pdf";
}

interface Line {
    text: string;
    from: number;
    to: number;
}

/** The header: the leading lines that are blank or `//` comments, with their offsets. */
function headerLines(source: string): Line[] {
    const out: Line[] = [];
    let from = 0;
    while (from <= source.length) {
        const end = source.indexOf("\n", from);
        const to = end < 0 ? source.length : end;
        const text = source.slice(from, to).replace(/\r$/, "");
        if (!COMMENT_OR_BLANK.test(text)) break;
        out.push({ text, from, to: from + text.length });
        if (end < 0) break;
        from = end + 1;
    }
    return out;
}

function exportLine(source: string): (Line & { value: string }) | null {
    for (const line of headerLines(source)) {
        const m = EXPORT_LINE.exec(line.text);
        if (m) return { ...line, value: m[1] };
    }
    return null;
}

/** Where this diagram's PDF goes, read from its header (see the module comment). */
export function exportTargetOf(source: string, hylPath: string): ExportTarget {
    const line = exportLine(source);
    if (!line) return { kind: "file", path: defaultExportTarget(hylPath), declared: false };
    if (line.value.toLowerCase() === NO_EXPORT) return { kind: "none" };
    return isValidExportTarget(line.value) ? { kind: "file", path: line.value, declared: true } : { kind: "invalid", value: line.value };
}

/** The one text edit that makes the header say `// export: <target>` (replacing an existing line). */
export function exportTargetEdit(source: string, target: string): { from: number; to: number; text: string } {
    const text = `// export: ${target.trim()}`;
    const line = exportLine(source);
    return line ? { from: line.from, to: line.to, text } : { from: 0, to: 0, text: `${text}\n` };
}

/** The file name of a new diagram: `.hyl` added unless it is there. */
export function diagramFileName(name: string): string {
    const trimmed = name.trim();
    return isHylimoPath(trimmed) ? trimmed : `${trimmed}.${HYLIMO_EXTENSION}`;
}

/** What a new diagram starts with: its export line and a class to drag about. */
export function diagramTemplate(hylPath: string): string {
    return [
        `// export: ${defaultExportTarget(hylPath)}`,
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

/**
 * Whether a diagram's PDF has to be rendered again: it does not exist yet, or the source was
 * written after it (both times are the server's `updated_at`, so no clock but the server's counts).
 */
export function isExportStale(source: Pick<EditorFile, "updated_at">, target: Pick<EditorFile, "updated_at" | "kind"> | undefined): boolean {
    if (!target) return true;
    if (target.kind !== "binary") return false; // a text file there is refused on upload, not re-rendered
    return Date.parse(target.updated_at) < Date.parse(source.updated_at);
}
