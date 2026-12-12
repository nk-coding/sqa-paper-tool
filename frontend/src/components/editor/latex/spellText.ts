/**
 * What the spell checker reads in a LaTeX file (pure): everything that is not prose is excluded
 * — command names, math, comments, the arguments of \cite, \ref, \label, \begin/\end and
 * similar, \verb and verbatim-like environments — and the rest is split into words.
 */
import { CITE_COMMANDS, MATH_ENVS, REF_COMMANDS } from "./structure";

/** Commands whose arguments are names, keys, paths or code: how many brace groups to skip (all by default). */
const ARG_COMMANDS: Record<string, number> = Object.fromEntries([
    ...[...CITE_COMMANDS, ...REF_COMMANDS].map((c) => [c, Infinity]),
    ...[
        "label", "begin", "end", "usepackage", "RequirePackage", "documentclass", "input", "include", "subfile", "includeonly",
        "includegraphics", "bibliography", "bibliographystyle", "addbibresource", "url", "newcommand", "renewcommand",
        "providecommand", "newenvironment", "renewenvironment", "DeclareMathOperator", "graphicspath", "setlength",
        "addtolength", "setcounter", "addtocounter", "newcounter", "hypersetup", "definecolor", "pagestyle",
        "thispagestyle", "pagenumbering", "vspace", "hspace", "lstinputlisting", "inputminted", "newtheorem",
        "settowidth", "nolinkurl", "pgfmathsetmacro", "tikzset", "pgfplotsset", "geometry", "ensuremath",
    ].map((c) => [c, Infinity]),
    ...["href", "textcolor", "colorbox", "color", "hyperref"].map((c) => [c, 1]),
]);

const DEF_COMMANDS = new Set(["def", "gdef", "edef", "xdef", "let"]);

const RAW_ENVS = new Set([
    ...MATH_ENVS, "math", "verbatim", "verbatim*", "Verbatim", "lstlisting", "minted", "comment", "tikzpicture", "tikzcd",
    "pgfpicture", "axis", "filecontents", "filecontents*",
]);

export type Ranges = [number, number][];

const isLetter = (c: string) => (c >= "a" && c <= "z") || (c >= "A" && c <= "Z") || c === "@";

/** End of the `{…}`/`[…]` group opened at `i` (exclusive), or the text end. */
function groupEnd(text: string, i: number): number {
    const open = text[i];
    const close = open === "{" ? "}" : "]";
    let depth = 0;
    for (let j = i; j < text.length; j++) {
        const c = text[j];
        if (c === "\\") j++;
        else if (c === open) depth++;
        else if (c === close && --depth === 0) return j + 1;
    }
    return text.length;
}

/** Skip up to `count` brace groups (and any bracket groups and spaces between them) after `i`. */
function skipArgs(text: string, i: number, count: number): number {
    let braces = 0;
    let j = i;
    for (;;) {
        let k = j;
        while (text[k] === " " || text[k] === "*") k++;
        if (text[k] === "[" || (text[k] === "{" && braces < count)) {
            if (text[k] === "{") braces++;
            j = groupEnd(text, k);
        } else {
            return j;
        }
    }
}

/** End of the math or raw text starting at `i` (after its opening delimiter `open`). */
function closeOf(text: string, i: number, close: string): number {
    const at = text.indexOf(close, i);
    return at < 0 ? text.length : at + close.length;
}

/** One command at `i` (a backslash): where the excluded range ends. */
function command(text: string, i: number): number {
    const next = text[i + 1] ?? "";
    if (next === "(") return closeOf(text, i + 2, "\\)");
    if (next === "[") return closeOf(text, i + 2, "\\]");
    if (!isLetter(next)) return Math.min(text.length, i + 2); // \\, \%, \$ …
    let j = i + 1;
    while (j < text.length && isLetter(text[j])) j++;
    const name = text.slice(i + 1, j);
    if (name === "verb" || name === "lstinline") {
        const delim = text[j] === "*" ? text[j + 1] : text[j];
        const from = text[j] === "*" ? j + 2 : j + 1;
        return delim === "{" ? groupEnd(text, from - 1) : closeOf(text, from, delim ?? "");
    }
    if (DEF_COMMANDS.has(name)) {
        // \def\name#1#2{body}: the defined name, its parameters and the body are code.
        const head = /^\s*\\[a-zA-Z@]+(?:#\d)*\s*/.exec(text.slice(j, j + 120));
        const k = j + (head?.[0].length ?? 0);
        return text[k] === "{" ? groupEnd(text, k) : k;
    }
    if (!(name in ARG_COMMANDS)) return j;
    const end = skipArgs(text, j, ARG_COMMANDS[name]);
    if (name === "begin") {
        const env = /^\s*\{([^{}]*)\}/.exec(text.slice(j, j + 80))?.[1];
        if (env && RAW_ENVS.has(env)) return closeOf(text, end, `\\end{${env}}`);
    }
    return end;
}

/**
 * Ranges of `text` (offsets + `base`) the spell checker must skip, sorted and merged:
 * commands, math, comments, arguments of key/name/path commands, raw environments.
 */
export function spellExclusions(text: string, base = 0): Ranges {
    const out: Ranges = [];
    const push = (from: number, to: number) => {
        const last = out[out.length - 1];
        if (last && from <= last[1] - base) last[1] = Math.max(last[1], to + base);
        else out.push([from + base, to + base]);
    };
    let i = 0;
    while (i < text.length) {
        const c = text[i];
        let end = i;
        if (c === "\\") end = command(text, i);
        else if (c === "%") end = text.indexOf("\n", i) < 0 ? text.length : text.indexOf("\n", i);
        else if (c === "$") end = text[i + 1] === "$" ? closeOf(text, i + 2, "$$") : closeOf(text, i + 1, "$");
        if (end > i) {
            push(i, end);
            i = end;
        } else {
            i++;
        }
    }
    return out;
}

export interface SpellWord { word: string; from: number; to: number }

const WORD = /\p{L}[\p{L}\p{M}'’]*/gu;

/** A word worth checking: two letters or more, no acronym (BERT, GPUs) and no camel case (iPhone, LaTeX). */
function checkable(word: string): boolean {
    if (word.length < 2 || word.length > 64) return false;
    return !/\p{Lu}.*\p{Lu}/u.test(word) && !/\p{Ll}\p{Lu}/u.test(word);
}

const ACCENT_BEFORE = /\\["'^~`=.]\{?$|\p{L}\}+$/u; // M\"|uller, M{\"u}|ller
const ACCENT_AFTER = /^\{?\\["'^~`=.]/; // M|\"uller

/**
 * The prose words of `text` with their offsets, outside `exclusions` and the extra `skip`
 * ranges (e.g. the parser's math spans). Fragments of words written with accent commands
 * (`M\"uller`, `M{\"u}ller`) are not words and are skipped.
 */
export function spellWords(text: string, skip: Ranges = []): SpellWord[] {
    const ranges = [...spellExclusions(text), ...skip].sort((a, b) => a[0] - b[0]);
    const out: SpellWord[] = [];
    let r = 0;
    for (const m of text.matchAll(WORD)) {
        let word = m[0].replace(/['’]+$/, "");
        const from = m.index!;
        let to = from + word.length;
        while (r < ranges.length && ranges[r][1] <= from) r++;
        let excluded = false;
        for (let k = r; k < ranges.length && ranges[k][0] < to && !excluded; k++) excluded = ranges[k][1] > from;
        if (excluded) continue;
        if (ACCENT_BEFORE.test(text.slice(Math.max(0, from - 4), from)) || ACCENT_AFTER.test(text.slice(to, to + 3))) continue;
        if (/['’]s$/.test(word)) {
            word = word.slice(0, -2); // possessive: check the noun
            to -= 2;
        }
        if (checkable(word)) out.push({ word, from, to });
    }
    return out;
}
