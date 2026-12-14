/**
 * draw.io diagrams in a project (docs/develop/drawio.md), the parts without draw.io itself: which
 * files they are, where they keep the export target, how the editor's XML is written into the
 * shared text, and what a new one starts with. Pure and cheap: the shell imports this, the draw.io
 * web app loads only in its frame.
 *
 * A `.drawio` file is draw.io's own uncompressed XML (`<mxfile>`), a live text file like any
 * other. **The export target is an XML comment** in the leading block of comments, blank lines and
 * the XML declaration: `<!-- export: figures/architecture.pdf -->`. draw.io ignores comments, so
 * the file still opens in draw.io anywhere; when the editor saves, the header is kept as it is and
 * only the `<mxfile>` part below it is replaced.
 */
import { headerLines, pdfBeside, type DiagramFormat, type TargetCodec, type TextEdit } from "./exportTarget";
import { extension } from "@/lib/writing/tree";

export const DRAWIO_EXTENSION = "drawio";

/** A header line: an XML comment on one line or the XML declaration. */
const HEADER_LINE = /^[ \t]*(<!--.*-->|<\?xml\b.*\?>)[ \t]*$/;
const EXPORT_LINE = /^[ \t]*<!--[ \t]*export:[ \t]*(.*?)[ \t]*-->[ \t]*$/i;
const DECLARATION = /^[ \t]*<\?xml\b/;

/** The export target as `<!-- export: … -->`, inserted after an XML declaration (which must stay first). */
export const xmlCommentTarget: TargetCodec = {
    read(source) {
        for (const line of headerLines(source, HEADER_LINE)) {
            const m = EXPORT_LINE.exec(line.text);
            if (m) return m[1];
        }
        return null;
    },
    edit(source, target) {
        const text = `<!-- export: ${target.trim()} -->`;
        const lines = headerLines(source, HEADER_LINE);
        const line = lines.find((l) => EXPORT_LINE.test(l.text));
        if (line) return { from: line.from, to: line.to, text };
        const declaration = lines.find((l) => DECLARATION.test(l.text));
        if (!declaration) return { from: 0, to: 0, text: `${text}\n` };
        return { from: declaration.to, to: declaration.to, text: `\n${text}` };
    },
};

export function isDrawioPath(path: string): boolean {
    return extension(path) === DRAWIO_EXTENSION;
}

/** The source split into its header (comments, declaration, blank lines; with its last line break) and the diagram. */
export function splitHeader(source: string): { header: string; body: string } {
    const lines = headerLines(source, HEADER_LINE);
    const last = lines.at(-1);
    if (!last) return { header: "", body: source };
    const end = source.charAt(last.to) === "\n" ? last.to + 1 : last.to;
    return { header: source.slice(0, end), body: source.slice(end) };
}

/** Attributes draw.io writes that only describe the browser or the view, not the diagram. */
const VOLATILE: Record<string, string[]> = {
    mxfile: ["host", "agent", "modified", "etag", "version"],
    mxGraphModel: ["dx", "dy"],
};

function dropAttributes(tag: string, names: string[]): string {
    return names.reduce((t, name) => t.replace(new RegExp(`\\s${name}="[^"]*"`), ""), tag);
}

/**
 * draw.io's XML as it is stored: without the volatile attributes (so a save from another browser,
 * window size or draw.io version changes no line by itself) and with a final line break.
 */
export function normalizeDrawioXml(xml: string): string {
    let out = xml.trim();
    for (const [element, names] of Object.entries(VOLATILE)) {
        out = out.replace(new RegExp(`<${element}\\b[^>]*>`, "g"), (tag) => dropAttributes(tag, names));
    }
    return `${out}\n`;
}

/**
 * The one edit that turns `current` into `next`, as small as whole lines allow: the common leading
 * and trailing lines stay, so a moved shape replaces its own lines only and edits elsewhere in the
 * shared text (another person's, at the same time) are not touched. Null when nothing changed.
 */
export function lineEdit(current: string, next: string): TextEdit | null {
    if (current === next) return null;
    const max = Math.min(current.length, next.length);
    let prefix = 0;
    while (prefix < max && current[prefix] === next[prefix]) prefix++;
    let suffix = 0;
    while (suffix < max - prefix && current[current.length - 1 - suffix] === next[next.length - 1 - suffix]) suffix++;
    // Widened to whole lines: back to the start of the first changed line, on to the end of the last.
    const from = prefix === 0 ? 0 : current.lastIndexOf("\n", prefix - 1) + 1;
    const end = current.length - suffix;
    const lineEnd = current.indexOf("\n", end);
    const to = lineEnd < 0 ? current.length : lineEnd;
    return { from, to, text: next.slice(from, next.length - suffix + (to - end)) };
}

/**
 * The edit that stores the editor's diagram `xml` in `source`: the header stays, the diagram part
 * changes by `lineEdit`. Null when the stored diagram is the same.
 */
export function diagramEdit(source: string, xml: string): TextEdit | null {
    const { header, body } = splitHeader(source);
    const edit = lineEdit(body, normalizeDrawioXml(xml));
    return edit && { from: edit.from + header.length, to: edit.to + header.length, text: edit.text };
}

/** The file name of a new diagram: `.drawio` added unless it is there. */
export function drawioFileName(name: string): string {
    const trimmed = name.trim();
    return isDrawioPath(trimmed) ? trimmed : `${trimmed}.${DRAWIO_EXTENSION}`;
}

/** What a new diagram starts with: its export line and one box to start from. */
export function drawioTemplate(path: string): string {
    return [
        `<!-- export: ${pdfBeside(path)} -->`,
        "<mxfile>",
        '  <diagram id="page-1" name="Page-1">',
        '    <mxGraphModel grid="1" gridSize="10" guides="1" tooltips="1" connect="1" arrows="1" fold="1" page="0" pageScale="1" pageWidth="850" pageHeight="1100" math="0" shadow="0">',
        "      <root>",
        '        <mxCell id="0" />',
        '        <mxCell id="1" parent="0" />',
        '        <mxCell id="2" parent="1" style="rounded=1;whiteSpace=wrap;html=1;" value="Paper" vertex="1">',
        '          <mxGeometry height="60" width="120" x="40" y="40" as="geometry" />',
        "        </mxCell>",
        "      </root>",
        "    </mxGraphModel>",
        "  </diagram>",
        "</mxfile>",
        "",
    ].join("\n");
}

export const drawioFormat: DiagramFormat = {
    id: "drawio",
    extension: DRAWIO_EXTENSION,
    target: xmlCommentTarget,
    newFile: { name: drawioFileName, template: drawioTemplate },
};
