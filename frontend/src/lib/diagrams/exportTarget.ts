/**
 * Diagram files and their PDFs, independent of the diagram language (docs/develop/diagrams.md):
 * where a diagram's PDF goes, how that is kept in the diagram's own text, and whether a PDF is
 * older than its source. Pure and cheap: the shell imports this, every diagram engine stays in its
 * lazy chunk. A diagram language plugs in as a `DiagramFormat` (`formats.ts`).
 *
 * **The export target lives in the diagram's own text**, as a header line such as
 * `// export: figures/architecture.pdf` (a comment, so the diagram language ignores it). It travels
 * with the file through renames, copies, zips and git, agents set it with the ordinary file tools,
 * and two people editing it at once merge like any other line. Without the line the PDF goes next
 * to the source (`figures/arch.hyl` → `figures/arch.pdf`); `export: none` turns the export off.
 * Paths are project-relative, the way `\includegraphics` in the main file reads them.
 */
import { extension, isValidPath } from "@/lib/writing/tree";
import type { EditorFile } from "@/lib/writing/types";

/** The value of the header line that turns the export off. */
export const NO_EXPORT = "none";

export type ExportTarget =
    | { kind: "file"; path: string; declared: boolean }
    | { kind: "none" }
    | { kind: "invalid"; value: string };

/** One replacement in a text, by offsets. */
export interface TextEdit {
    from: number;
    to: number;
    text: string;
}

/** How a diagram language keeps the export target in its source. */
export interface TargetCodec {
    /** The declared value (trimmed), or null when the source declares none. */
    read(source: string): string | null;
    /** The one edit that makes the source declare `target` (replacing a declaration it has). */
    edit(source: string, target: string): TextEdit;
}

/** A diagram language as the project sees it: its files and where it keeps the export target. */
export interface DiagramFormat {
    /** Stable id, the key of the format's renderer (`components/editor/diagrams/export.ts`). */
    id: string;
    /** File extension without the dot, lower case. */
    extension: string;
    target: TargetCodec;
    /** A new diagram of this language (the file tree's "New … diagram"). */
    newFile: {
        /** The file name for what was typed (the extension added unless it is there). */
        name(typed: string): string;
        /** What the file starts with: its export line and something to start from. */
        template(path: string): string;
    };
}

/** The PDF beside the source: same folder, same name, `.pdf`. */
export function pdfBeside(path: string): string {
    const ext = extension(path);
    return ext ? `${path.slice(0, -ext.length)}pdf` : `${path}.pdf`;
}

/** A target the server takes as a path and LaTeX as a figure: a valid project path ending in `.pdf`. */
export function isValidExportTarget(path: string): boolean {
    return isValidPath(path) && extension(path) === "pdf";
}

/** The target a declared value (or none) means for the diagram at `path`. */
export function resolveExportTarget(declared: string | null, path: string): ExportTarget {
    if (declared === null) return { kind: "file", path: pdfBeside(path), declared: false };
    if (declared.toLowerCase() === NO_EXPORT) return { kind: "none" };
    return isValidExportTarget(declared) ? { kind: "file", path: declared, declared: true } : { kind: "invalid", value: declared };
}

/** One line of a source, without its line break, with its offsets. */
export interface Line {
    text: string;
    from: number;
    to: number;
}

const escape = (s: string) => s.replace(/[.*+?^${}()|[\]\\/]/g, "\\$&");

/** The header: the leading lines that are blank or match `comment`, with their offsets. */
export function headerLines(source: string, comment: RegExp): Line[] {
    const out: Line[] = [];
    let from = 0;
    while (from <= source.length) {
        const end = source.indexOf("\n", from);
        const to = end < 0 ? source.length : end;
        const text = source.slice(from, to).replace(/\r$/, "");
        if (text.trim() !== "" && !comment.test(text)) break;
        out.push({ text, from, to: from + text.length });
        if (end < 0) break;
        from = end + 1;
    }
    return out;
}

/**
 * The codec for languages with line comments: the target is a `<prefix> export: <path>` line among
 * the leading comment and blank lines (an export line below the first line of code does not count).
 */
export function lineCommentTarget(prefix: string): TargetCodec {
    const comment = new RegExp(`^[ \\t]*${escape(prefix)}`);
    const exportLine = new RegExp(`^[ \\t]*${escape(prefix)}[ \\t]*export:[ \\t]*(.*?)[ \\t]*$`, "i");
    const find = (source: string) => {
        for (const line of headerLines(source, comment)) {
            const m = exportLine.exec(line.text);
            if (m) return { ...line, value: m[1] };
        }
        return null;
    };
    return {
        read: (source) => find(source)?.value ?? null,
        edit(source, target) {
            const text = `${prefix} export: ${target.trim()}`;
            const line = find(source);
            return line ? { from: line.from, to: line.to, text } : { from: 0, to: 0, text: `${text}\n` };
        },
    };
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
