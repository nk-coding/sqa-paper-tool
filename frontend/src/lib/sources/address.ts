/**
 * Source evidence addresses (ADR 2 §2), the frontend's half of `sources/address.py`:
 * `src:<key>@<version>#<selector>` (stored), `src:<key>#<selector>` (the head when attached),
 * `file:<path>#<selector>`. Selectors used by the viewers here: lines `L10` / `L10-L42`
 * (code, logs, notes) and paragraphs `p:2` / `p:2-4` (notes); other kinds bring their own.
 */

export interface SourceAddress {
    scheme: "src" | "file";
    target: string;
    version: string | null;
    selector: string;
}

export interface LineSpan {
    start: number;
    end: number;
}

const ADDRESS = /^(src|file):([^@#]+)(?:@([^#]+))?(?:#(.*))?$/i;
const LINES = /^L([1-9]\d*)(?:-L?([1-9]\d*))?$/;
const PARAGRAPHS = /^p:([1-9]\d*)(?:-(?:p:)?([1-9]\d*))?$/;

export function isSourceAddress(text: string | null | undefined): boolean {
    return /^(src|file):/i.test(String(text ?? "").trim());
}

export function parseSourceAddress(text: string): SourceAddress | null {
    const m = ADDRESS.exec(String(text ?? "").trim());
    if (!m) return null;
    return { scheme: m[1].toLowerCase() as "src" | "file", target: m[2], version: m[3] || null, selector: m[4] || "" };
}

/** `src:<key>[@<version>][#<selector>]`; no selector cites the whole source. */
export function sourceAddress(key: string, version?: string | null, selector?: string | null): string {
    return `src:${key}${version ? `@${version}` : ""}${selector ? `#${selector}` : ""}`;
}

function span(a: number, b: number): LineSpan {
    return a <= b ? { start: a, end: b } : { start: b, end: a };
}

/** The canonical line selector: `L7` for one line, else `L3-L9` (ends sorted). */
export function linesSelector(a: number, b: number = a): string {
    const s = span(a, b);
    return s.start === s.end ? `L${s.start}` : `L${s.start}-L${s.end}`;
}

export function parseLines(selector: string | null | undefined): LineSpan | null {
    const m = LINES.exec(String(selector ?? "").trim());
    return m ? span(Number(m[1]), Number(m[2] ?? m[1])) : null;
}

/** The canonical paragraph selector: `p:2` or `p:2-4`. */
export function paragraphSelector(a: number, b: number = a): string {
    const s = span(a, b);
    return s.start === s.end ? `p:${s.start}` : `p:${s.start}-${s.end}`;
}

export function parseParagraphs(selector: string | null | undefined): LineSpan | null {
    const m = PARAGRAPHS.exec(String(selector ?? "").trim());
    return m ? span(Number(m[1]), Number(m[2] ?? m[1])) : null;
}

/** The lines of a text as the server counts them: any line ending, a final newline ignored. */
export function textLines(text: string): string[] {
    const rows = text.replace(/\r\n?/g, "\n").split("\n");
    if (rows.length && rows[rows.length - 1] === "") rows.pop();
    return rows;
}

/** 1-based first/last line of every block of non-blank lines (a note's paragraphs, `p:<n>`). */
export function paragraphsOf(text: string): LineSpan[] {
    const out: LineSpan[] = [];
    let start: number | null = null;
    textLines(text).forEach((line, i) => {
        const n = i + 1;
        if (line.trim() && start === null) start = n;
        else if (!line.trim() && start !== null) {
            out.push({ start, end: n - 1 });
            start = null;
        }
    });
    if (start !== null) out.push({ start, end: textLines(text).length });
    return out;
}

/** The paragraphs a line range touches, as a selector (null outside every paragraph). */
export function paragraphsTouching(text: string, lines: LineSpan): string | null {
    const paras = paragraphsOf(text);
    const hit = paras.map((p, i) => ({ ...p, no: i + 1 })).filter((p) => p.end >= lines.start && p.start <= lines.end);
    return hit.length ? paragraphSelector(hit[0].no, hit[hit.length - 1].no) : null;
}

/** The lines a selector covers in `text` (lines and paragraphs; anything else: null). */
export function selectorLines(selector: string | null | undefined, text: string): LineSpan | null {
    const lines = parseLines(selector);
    if (lines) return lines;
    const paras = parseParagraphs(selector);
    if (!paras) return null;
    const all = paragraphsOf(text);
    const first = all[paras.start - 1];
    const last = all[paras.end - 1];
    return first && last ? { start: first.start, end: last.end } : null;
}
