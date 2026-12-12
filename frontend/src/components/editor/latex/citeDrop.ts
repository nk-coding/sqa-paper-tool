/**
 * Citing by drag & drop, the text part (pure): where the `\cite{key}` of a paper item dropped at an
 * offset goes, and the quotation Alt+drop inserts. Mirrors the server's `writing/citing.py` (the
 * `cite_item` agent tool), so a person and an agent get the same text:
 *
 * - a drop inside the braces of a `\cite…{…}` or right after one (only spaces between) appends the
 *   key to it instead of nesting a second command (a key already there changes nothing);
 * - a new cite after a letter or digit gets a tie (`word~\cite{key}`);
 * - a quotation is `\enquote{…}` when the project loads csquotes, else ``` ``…'' ```, LaTeX-escaped
 *   and cut at a word boundary to {@link MAX_QUOTE_CHARS}, followed by `~\cite{key}`.
 */

export const MAX_QUOTE_CHARS = 400;

/** One text edit plus where the cite (and the inserted passage) end up in the text after it. */
export interface CiteDropEdit {
    from: number;
    to: number;
    insert: string;
    /** Start of what was inserted (the quotation, or the cite): the claim's sentence is found around it. */
    spanStart: number;
    citeStart: number;
    citeEnd: number;
}

const CITE_CMD = String.raw`\\(?!nocite\b)[A-Za-z]*[cC]ite[A-Za-z]*\*?(?:[ \t]*\[[^\]\n]*\]){0,2}[ \t]*`;
const CITE_TAIL = new RegExp(CITE_CMD + String.raw`\{([^{}\n]*)\}[ \t]*$`);
const CITE_OPEN = new RegExp(CITE_CMD + String.raw`\{([^{}\n]*)$`);
const USEPACKAGE = /\\(?:usepackage|RequirePackage)\s*(?:\[[^\]]*\])?\s*\{([^}]*)\}/g;
const COMMENT = /(?<!\\)%[^\n]*/g;
const SPECIAL: Record<string, string> = {
    "\\": "\\textbackslash{}", "{": "\\{", "}": "\\}", $: "\\$", "&": "\\&", "%": "\\%", "#": "\\#",
    _: "\\_", "^": "\\^{}", "~": "\\~{}",
};

const keysOf = (group: string) => group.split(",").map((k) => k.trim()).filter(Boolean);
const isAlnum = (c: string | undefined) => !!c && /[\p{L}\p{N}]/u.test(c);

function append(text: string, cmdStart: number, openBrace: number, close: number, key: string): CiteDropEdit {
    const group = text.slice(openBrace + 1, close);
    const sep = !group.trim() || group.trimEnd().endsWith(",") ? "" : ",";
    const insert = keysOf(group).includes(key) ? "" : sep + key;
    return { from: close, to: close, insert, spanStart: cmdStart, citeStart: cmdStart, citeEnd: close + 1 + insert.length };
}

/** The edit that appends `key` to a cite the offset is inside of or right behind, if any. */
function adjacentCite(text: string, offset: number, key: string): CiteDropEdit | null {
    const before = text.slice(0, offset);
    const lineStart = before.lastIndexOf("\n") + 1;
    const line = before.slice(lineStart);
    const inside = CITE_OPEN.exec(line);
    if (inside) {
        const close = text.indexOf("}", offset);
        const rest = close >= 0 ? text.slice(offset, close) : "\n";
        if (!rest.includes("\n") && !rest.includes("{")) {
            const start = lineStart + inside.index;
            return append(text, start, start + inside[0].length - inside[1].length - 1, close, key);
        }
    }
    const tail = CITE_TAIL.exec(line);
    if (!tail) return null;
    const start = lineStart + tail.index;
    const close = start + tail[0].trimEnd().length - 1;
    return append(text, start, close - tail[1].length - 1, close, key);
}

function lead(text: string, offset: number): string {
    const prev = offset > 0 ? text[offset - 1] : "\n";
    if (isAlnum(prev)) return "~";
    return /\s/.test(prev) || "~([{".includes(prev) ? "" : " ";
}

const trail = (text: string, offset: number) => (isAlnum(text[offset]) ? " " : "");
const clamp = (text: string, offset: number) => Math.max(0, Math.min(offset, text.length));

/** Where `\cite{key}` goes for a drop at `offset` of `text`. */
export function citeEdit(text: string, offset: number, key: string): CiteDropEdit {
    const at = clamp(text, offset);
    const merged = adjacentCite(text, at, key);
    if (merged) return merged;
    const l = lead(text, at);
    const cite = `\\cite{${key}}`;
    const start = at + l.length;
    return { from: at, to: at, insert: l + cite + trail(text, at), spanStart: start, citeStart: start, citeEnd: start + cite.length };
}

/** Plain text as LaTeX source: whitespace collapsed, special characters escaped. */
export function latexEscape(text: string): string {
    return [...text.split(/\s+/).filter(Boolean).join(" ")].map((c) => SPECIAL[c] ?? c).join("");
}

/** The escaped quotation of `text`, cut at a word boundary to `limit` characters (`~\ldots{}`). */
export function quoteText(text: string, limit = MAX_QUOTE_CHARS): string {
    const flat = text.split(/\s+/).filter(Boolean).join(" ");
    if (flat.length <= limit) return latexEscape(flat);
    let cut = flat.slice(0, limit);
    const space = cut.lastIndexOf(" ");
    if (space > limit * 0.6) cut = cut.slice(0, space);
    return latexEscape(cut.replace(/[ ,;:]+$/, "")) + "~\\ldots{}";
}

/** A quotation of `quote` followed by `~\cite{key}` at `offset`. */
export function quoteEdit(text: string, offset: number, key: string, quote: string, csquotes: boolean): CiteDropEdit {
    const at = clamp(text, offset);
    const body = quoteText(quote);
    const quoted = csquotes ? `\\enquote{${body}}` : `\`\`${body}''`;
    const l = lead(text, at).replace("~", " ");
    const cite = `~\\cite{${key}}`;
    const start = at + l.length;
    return {
        from: at, to: at, insert: l + quoted + cite + trail(text, at),
        spanStart: start, citeStart: start + quoted.length + 1, citeEnd: start + quoted.length + cite.length,
    };
}

/** Whether `text` loads csquotes (`\usepackage{…,csquotes,…}`, comments ignored). */
export function loadsCsquotes(text: string): boolean {
    const masked = text.replace(COMMENT, "");
    return [...masked.matchAll(USEPACKAGE)].some((m) => keysOf(m[1]).includes("csquotes"));
}
