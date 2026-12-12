/**
 * Where a text selection in the compiled PDF stands in the LaTeX source, so a comment, claim or
 * suggestion made on the PDF is anchored on the source text it shows (the other way round from
 * passageMatch.ts, which finds a source passage in the PDF).
 *
 * - The source is projected to the text it renders (`renderedText`): commands, braces, comments and
 *   math dropped, citation-like commands with their arguments, a map back to source offsets kept.
 * - The selection's words are found in it loosely (whitespace, hyphens, quotes, ligatures; looseMatch):
 *   the longest run of words is the anchor (the occurrence nearest the hint: the selection start as
 *   the build's positions or SyncTeX know it), the words before and after it are chained on, each run
 *   within a short gap of the last. Text TeX made up (citation labels, numbering, math) is not found
 *   and the range spans across it.
 *
 * Pure (no DOM); offsets are UTF-16 offsets of the source.
 */
import { normalizeLoose } from "@/components/pdf/looseMatch";
import type { PagePoint } from "@/components/pdf/selection";

export interface Projection {
    text: string;
    /** Source offset of each character of `text`. */
    map: number[];
}

/** Commands whose arguments never show as text (all their [..] and {..} groups go). */
const SILENT = /^(?:[a-zA-Z]*cite[a-zA-Z]*|[a-zA-Z]*ref|label|url|includegraphics|input|include|bibliography(?:style)?|color|[hv]space\*?|begin|end|documentclass|usepackage|(?:re)?newcommand|def|setlength|addbibresource)$/;
/** Commands whose first {..} argument never shows (a colour, a link target). */
const FIRST_SILENT = /^(?:textcolor|colorbox|href)$/;
/** One-character commands that print their character. */
const ESCAPED = "%&_#${}";

/** End of a balanced group opened at `i` (`{`..`}` or `[`..`]`), exclusive. */
function groupEnd(src: string, i: number, open: string, close: string): number {
    let depth = 0;
    for (let k = i; k < src.length; k++) {
        if (src[k] === "\\") k++;
        else if (src[k] === open) depth++;
        else if (src[k] === close && --depth === 0) return k + 1;
    }
    return src.length;
}

/** Skip whitespace (one line break at most), then the optional and required groups, from `i`. */
function skipGroups(src: string, i: number, max: number): number {
    for (let n = 0; n < max; n++) {
        let k = i;
        while (src[k] === " " || src[k] === "\t") k++;
        if (src[k] === "\n") k++;
        while (src[k] === " " || src[k] === "\t") k++;
        if (src[k] === "{") i = groupEnd(src, k, "{", "}");
        else if (src[k] === "[") i = groupEnd(src, k, "[", "]");
        else break;
    }
    return i;
}

/** After `\` at `i`: where the command ends, what it prints (with the source offset of that text). */
function command(src: string, i: number): { next: number; out: string; at: number } {
    const c = src[i + 1] ?? "";
    if (/[a-zA-Z]/.test(c)) {
        let k = i + 1;
        while (k < src.length && /[a-zA-Z]/.test(src[k])) k++;
        if (src[k] === "*") k++;
        const name = src.slice(i + 1, k);
        if (SILENT.test(name)) return { next: skipGroups(src, k, 8), out: "", at: i };
        if (FIRST_SILENT.test(name)) {
            let j = k;
            while (src[j] === "[") j = groupEnd(src, j, "[", "]");
            return { next: src[j] === "{" ? groupEnd(src, j, "{", "}") : k, out: "", at: i };
        }
        return { next: k, out: "", at: i };
    }
    if (c === "(" || c === "[") {
        const close = src.indexOf(c === "(" ? "\\)" : "\\]", i + 2);
        return { next: close < 0 ? src.length : close + 2, out: " ", at: i };
    }
    if (ESCAPED.includes(c) && c) return { next: i + 2, out: c, at: i + 1 };
    // \\ \, \; \  and accents (\'e keeps its letter): a space at most.
    return { next: i + 2, out: c === "'" || c === "`" || c === '"' || c === "^" || c === "~" ? "" : " ", at: i };
}

/** The text the source `src` renders, with a map back to source offsets. */
export function renderedText(src: string): Projection {
    let text = "";
    const map: number[] = [];
    const put = (s: string, at: number) => {
        text += s;
        for (let k = 0; k < s.length; k++) map.push(at);
    };
    for (let i = 0; i < src.length; ) {
        const ch = src[i];
        if (ch === "%") {
            const eol = src.indexOf("\n", i);
            i = eol < 0 ? src.length : eol;
        } else if (ch === "\\") {
            const c = command(src, i);
            if (c.out) put(c.out, c.at);
            i = c.next;
        } else if (ch === "$") {
            const double = src[i + 1] === "$";
            const close = src.indexOf(double ? "$$" : "$", i + (double ? 2 : 1));
            put(" ", i);
            i = close < 0 ? src.length : close + (double ? 2 : 1);
        } else if (ch === "{" || ch === "}") {
            i++;
        } else {
            put(ch === "~" ? " " : ch, i);
            i++;
        }
    }
    return { text, map };
}

/** A run longer than this (normalised) is a safe anchor; shorter ones only chain on. */
const MIN_ANCHOR = 6;
/** Most source characters between two chained runs (a \cite{…} or some math between them). */
const GAP = 160;
/** A run shorter than MIN_ANCHOR chains on only this close (a word right after the last: "a", "of"). */
const NEAR = 3;

/** Whether a run of `len` normalised characters may sit `gap` source characters from the last one. */
const fits = (len: number, gap: number) => gap <= (len >= MIN_ANCHOR ? GAP : NEAR);

interface Hay {
    norm: string;
    /** Source offset of each normalised character. */
    src: (k: number) => number;
}

function hayOf(source: string): Hay {
    const p = renderedText(source);
    const { norm, map } = normalizeLoose(p.text);
    return { norm, src: (k) => p.map[map[k]] };
}

/** Largest `n` in [lo, hi] with `ok(n)`, for a monotone `ok` (true up to some point); lo - 1 if none. */
function largest(lo: number, hi: number, ok: (n: number) => boolean): number {
    let best = lo - 1;
    while (lo <= hi) {
        const mid = (lo + hi) >> 1;
        if (ok(mid)) {
            best = mid;
            lo = mid + 1;
        } else hi = mid - 1;
    }
    return best;
}

interface Run {
    /** Words [i, j) of the selection. */
    i: number;
    j: number;
    /** Normalised offsets of the occurrence, [at, end). */
    at: number;
    end: number;
}

/** The occurrence of `pin` nearest the source offset `hint`, or -1. */
function nearest(hay: Hay, pin: string, hint: number): number {
    let best = -1;
    for (let at = hay.norm.indexOf(pin); at >= 0; at = hay.norm.indexOf(pin, at + 1)) {
        if (best < 0 || Math.abs(hay.src(at) - hint) < Math.abs(hay.src(best) - hint)) best = at;
    }
    return best;
}

/** The longest run of words found anywhere (ties: the earliest), placed nearest `hint`. */
function anchorRun(hay: Hay, pin: (i: number, j: number) => string, n: number, hint: number): Run | null {
    let best: { i: number; j: number; len: number } | null = null;
    for (let i = 0; i < n; i++) {
        const j = largest(i + 1, n, (m) => hay.norm.includes(pin(i, m)));
        const len = j > i ? pin(i, j).length : 0;
        if (len >= MIN_ANCHOR && (!best || len > best.len)) best = { i, j, len };
        if (j === n) break; // nothing after i can be longer
    }
    if (!best) return null;
    const at = nearest(hay, pin(best.i, best.j), hint);
    return { i: best.i, j: best.j, at, end: at + best.len };
}

/**
 * Chain the words after `run`: each next run is the longest that starts within GAP source characters
 * of the last one's end (the search is monotone in the run's length); a short one only right after it.
 */
function chainForward(hay: Hay, pin: (i: number, j: number) => string, n: number, run: Run): Run {
    let last = run;
    for (let i = run.j; i < n; ) {
        const startAfter = last.end;
        const gapTo = (at: number) => hay.src(at) - hay.src(Math.max(0, startAfter - 1)) - 1;
        const near = (p: string) => {
            const at = hay.norm.indexOf(p, startAfter);
            return at >= 0 && gapTo(at) <= GAP ? at : -1;
        };
        const j = largest(i + 1, n, (m) => near(pin(i, m)) >= 0);
        const at = j > i ? near(pin(i, j)) : -1;
        if (at < 0 || !fits(pin(i, j).length, gapTo(at))) {
            i++; // a word TeX made up (a citation label, a number) or found only elsewhere: skip it
            continue;
        }
        last = { i, j, at, end: at + pin(i, j).length };
        i = j;
    }
    return last;
}

/** Chain the words before `run`, the mirror image of `chainForward`. */
function chainBackward(hay: Hay, pin: (i: number, j: number) => string, run: Run): Run {
    let first = run;
    for (let j = run.i; j > 0; ) {
        const endBefore = first.at;
        const gapTo = (at: number, len: number) => hay.src(endBefore) - hay.src(at + len - 1) - 1;
        const near = (p: string) => {
            if (endBefore < p.length) return -1;
            const at = hay.norm.lastIndexOf(p, endBefore - p.length);
            return at >= 0 && gapTo(at, p.length) <= GAP ? at : -1;
        };
        // The smallest i whose words [i, j) end just before: the largest count k = j - i.
        const k = largest(1, j, (c) => near(pin(j - c, j)) >= 0);
        const at = k >= 1 ? near(pin(j - k, j)) : -1;
        if (at < 0 || !fits(pin(j - k, j).length, gapTo(at, pin(j - k, j).length))) {
            j--;
            continue;
        }
        first = { i: j - k, j, at, end: at + pin(j - k, j).length };
        j -= k;
    }
    return first;
}

/** A citation, reference or inline math right after a passage: what a selection ending on its label shows. */
const LABEL_AFTER = /^[ \t~]*(?:\\[a-zA-Z]*(?:cite|ref)[a-zA-Z]*\*?(?:\s*\[[^\]]*\])*\s*\{[^{}]*\}|\$[^$\n]*\$)/;

/** How far a range reaches to close a group it cuts (the rest of a word, a short argument). */
const GROUP_REACH = 80;
/** How far back it reaches to open one (a command right before it; never half a sentence). */
const OPENER_REACH = 24;

/** Where the group whose `{` is unmatched before `start` opens (with its command), or -1. */
function openerBefore(src: string, start: number): number {
    let depth = 0;
    for (let k = start - 1; k >= Math.max(0, start - OPENER_REACH); k--) {
        if (src[k] === "}" && src[k - 1] !== "\\") depth++;
        else if (src[k] === "{" && src[k - 1] !== "\\" && depth-- === 0) {
            const cmd = /\\[a-zA-Z]+\*?(?:\[[^\]]*\])*$/.exec(src.slice(Math.max(0, k - 60), k));
            return cmd ? k - cmd[0].length : k;
        }
    }
    return -1;
}

/** Widen `[start, end)` over the braces it cuts: a group opened inside is closed, one closed inside opened. */
function balance(src: string, start: number, end: number): { start: number; end: number } {
    const opened: number[] = [];
    let closedOutside = false;
    for (let k = start; k < end; k++) {
        if (src[k] === "\\") k++;
        else if (src[k] === "{") opened.push(k);
        else if (src[k] === "}" && opened.pop() === undefined) closedOutside = true;
    }
    if (opened.length) {
        const close = groupEnd(src, opened[0], "{", "}");
        if (close - end <= GROUP_REACH) end = Math.max(end, close);
    }
    if (closedOutside) {
        const open = openerBefore(src, start);
        if (open >= 0) start = open;
    }
    return { start, end };
}

/**
 * The source range `[start, end)` of `source` that renders the PDF selection `selected`, placed nearest
 * the source offset `hint`; null when no run of its words is found.
 */
export function locateSelection(source: string, selected: string, hint: number): { start: number; end: number } | null {
    const hay = hayOf(source);
    const words = selected.split(/\s+/).map((w) => normalizeLoose(w).norm).filter(Boolean);
    const pin = (i: number, j: number) => words.slice(i, j).join("");
    const total = pin(0, words.length).length;
    const anchor = anchorRun(hay, pin, words.length, hint);
    if (!anchor || anchor.at < 0) {
        // A selection shorter than an anchor (one short word) is found as a whole, near the hint.
        if (!total || total >= MIN_ANCHOR) return null;
        const at = nearest(hay, pin(0, words.length), hint);
        return at < 0 ? null : { start: hay.src(at), end: hay.src(at + total - 1) + 1 };
    }
    const first = chainBackward(hay, pin, anchor);
    const last = chainForward(hay, pin, words.length, anchor);
    let end = hay.src(last.end - 1) + 1;
    if (last.j < words.length) {
        // The selection goes on with words the source does not spell out: take the citation or math there.
        for (let m = LABEL_AFTER.exec(source.slice(end)); m; m = LABEL_AFTER.exec(source.slice(end))) end += m[0].length;
    }
    return balance(source, hay.src(first.at), end);
}

/** Offset of the start of 1-based line `line` in `text` (clamped). */
export function lineStart(text: string, line: number): number {
    let at = 0;
    for (let n = 1; n < line; n++) {
        const nl = text.indexOf("\n", at);
        if (nl < 0) return text.length;
        at = nl + 1;
    }
    return at;
}

/** A recorded sentence start (lib/positions): its source point and where it stands in the PDF. */
export interface SentenceStart {
    path: string;
    line: number;
    col: number;
    side: "start" | "end";
    pos: { page: number; x: number; y: number; h: number };
}

/**
 * The source point of the last sentence that starts before `p` in the PDF (page, then line, then x),
 * from the build's positions: where a selection there begins, up to a sentence. Null when none does.
 */
export function sentenceBefore(sentences: readonly SentenceStart[], p: PagePoint): SentenceStart | null {
    let best: SentenceStart | null = null;
    const key = (s: SentenceStart) => [s.pos.page, s.pos.y, s.pos.x];
    for (const s of sentences) {
        if (s.side !== "start" || s.pos.page > p.page) continue;
        const tol = Math.max(2, s.pos.h * 0.6);
        // A selection point is the middle of its line; a recorded position is the baseline below it.
        const above = s.pos.page < p.page || s.pos.y < p.y - tol;
        const onLine = s.pos.page === p.page && Math.abs(s.pos.y - p.y) <= tol && s.pos.x <= p.x + 1;
        if (!above && !onLine) continue;
        if (!best) best = s;
        else {
            const [a, b] = [key(s), key(best)];
            if (a[0] > b[0] || (a[0] === b[0] && (a[1] > b[1] + tol || (Math.abs(a[1] - b[1]) <= tol && a[2] > b[2])))) best = s;
        }
    }
    return best;
}
