/**
 * Where a passage of the LaTeX source stands in a page's text layer, so its mark follows the text
 * like a selection. SyncTeX only knows source lines (a paragraph is often one line), so it gives the
 * page and the region; the words themselves are found here:
 *
 * - the source is cut into the runs of text it renders as such (`passageSegments`): comments
 *   dropped, simple markup stripped (`plainText`), and cut where the rendered form is unknown
 *   (`\cite`, `\ref`, math, footnotes);
 * - each run is found loosely (whitespace, line-end hyphens, quotes, ligatures; lib looseMatch) in
 *   reading order inside the region; a run cut by a page or column break is found by its longest
 *   prefix or suffix of words;
 * - the mark spans from the first to the last run found, so a rendered citation between two runs
 *   is part of it; a citation or reference at the passage's start or end (`embeddings~\cite{…}`)
 *   stays as an empty run there, and the mark takes in the marker the page shows beside it
 *   (`[10], [12], [14]`, `(Smith, 2024)`, `3.2`).
 *
 * Pure (no DOM). The painter turns the range into one rect per line fragment (`mergeLineRects`).
 */
import { plainText } from "@/components/editor/latex/scan";
import { normalizeLoose, type LooseMatch } from "./looseMatch";

/** Commands and math whose rendered text cannot be predicted from the source. */
const OPAQUE =
    /\\(?:[a-zA-Z]*cite[a-zA-Z]*|[a-zA-Z]*ref|footnote|url|label|includegraphics)\*?(?:\[[^\]]*\]){0,2}\{[^{}]*\}|\$\$[\s\S]*?\$\$|\$[^$]*\$|\\\([\s\S]*?\\\)|\\\[[\s\S]*?\\\]/g;

/** A citation or reference: what an empty run at a passage's edge stands for. */
const MARKER_COMMAND = /^\\[a-zA-Z]*(?:cite|ref)/;

/** How a citation or reference renders: bracket groups, one parenthesis, or a number. */
const MARKER = String.raw`(?:\[[^\][\n]{1,60}\](?:\s*[,;–-]?\s*\[[^\][\n]{1,60}\])*|\([^()\n]{1,100}\)|[A-Z]?\d+(?:\.\d+)*[a-z]?)`;
const MARKER_AFTER = new RegExp(String.raw`^\s*${MARKER}`);
const MARKER_BEFORE = new RegExp(String.raw`${MARKER}\s*$`);

/** A run shorter than this (compared loosely) is too common to find on its own. */
const MIN_RUN = 4;
/** A prefix or suffix of a cut run must be at least this long (compared loosely). */
const MIN_PART = 12;

const renders = (piece: string) => normalizeLoose(plainText(piece).replace(/---?/g, " ")).norm.length >= MIN_RUN;

/**
 * The runs of plain text a LaTeX passage renders, in order; an empty run first or last where the
 * passage starts or ends with a citation or reference (only punctuation beyond it).
 */
export function passageSegments(latex: string): string[] {
    const source = latex.replace(/(^|[^\\])%.*$/gm, "$1");
    const runs = source
        .split(OPAQUE)
        .map((piece) => plainText(piece).replace(/---?/g, " "))
        .filter((piece) => normalizeLoose(piece).norm.length >= MIN_RUN);
    const opaque = [...source.matchAll(OPAQUE)];
    if (!runs.length || !opaque.length) return runs;
    const first = opaque[0];
    const last = opaque[opaque.length - 1];
    const lead = MARKER_COMMAND.test(first[0]) && !renders(source.slice(0, first.index));
    const tail = MARKER_COMMAND.test(last[0]) && !renders(source.slice(last.index + last[0].length));
    return [...(lead ? [""] : []), ...runs, ...(tail ? [""] : [])];
}

/** `range` of `text` widened over the citation markers that stand where `segments` has empty edge runs. */
function withMarkers(text: string, segments: readonly string[], range: LooseMatch): LooseMatch {
    let { start, end } = range;
    if (segments[0] === "") {
        const before = text.slice(Math.max(0, start - 200), start).match(MARKER_BEFORE);
        if (before) start -= before[0].length;
    }
    if (segments.length > 1 && segments[segments.length - 1] === "") {
        const after = text.slice(end, end + 200).match(MARKER_AFTER);
        if (after) end += after[0].length;
    }
    return { start, end };
}

interface Hay {
    norm: string;
    map: number[];
    allowed: (offset: number) => boolean;
}

/** First loose occurrence of `pin` at or after `from` (normalised offsets) that starts where allowed. */
function find(hay: Hay, pin: string, from: number): number {
    for (let at = hay.norm.indexOf(pin, from); at >= 0; at = hay.norm.indexOf(pin, at + 1)) {
        if (hay.allowed(hay.map[at])) return at;
    }
    return -1;
}

/** A run cut by a page or column break: its longest prefix, else its longest suffix, of words. */
function findPart(hay: Hay, run: string, from: number): { at: number; len: number } | null {
    const words = run.split(/\s+/).filter(Boolean);
    for (let k = words.length - 1; k >= 1; k--) {
        for (const part of [words.slice(0, k), words.slice(words.length - k)]) {
            const pin = normalizeLoose(part.join(" ")).norm;
            if (pin.length < MIN_PART) continue;
            const at = find(hay, pin, from);
            if (at >= 0) return { at, len: pin.length };
        }
    }
    return null;
}

/** The normalised span of the runs found in `hay`, and whether every run was found uncut; or null. */
function findRuns(hay: Hay, segments: readonly string[]): { first: number; last: number; whole: boolean } | null {
    let cursor = 0;
    let first = -1;
    let last = -1;
    let wanted = 0;
    let whole = true;
    for (const run of segments) {
        if (!run) continue;
        const pin = normalizeLoose(run).norm;
        wanted += pin.length;
        const at = find(hay, pin, cursor);
        const hit = at >= 0 ? { at, len: pin.length } : findPart(hay, run, cursor);
        if (at < 0) whole = false;
        if (!hit) continue;
        if (first < 0) first = hit.at;
        last = hit.at + hit.len - 1;
        cursor = hit.at + hit.len;
    }
    if (first < 0) return null;
    // Runs found far apart are not one passage (a run matched somewhere else on the page).
    if (last - first + 1 > wanted * 2 + 200) return null;
    return { first, last, whole };
}

/**
 * The character range of `text` (a page's joined text items) that shows the passage `segments`,
 * or null. `allowed(offset)` narrows where a run may start (the SyncTeX region of the page).
 */
export function matchPassage(text: string, segments: readonly string[], allowed: (offset: number) => boolean = () => true): LooseMatch | null {
    const hay = { ...normalizeLoose(text), allowed };
    const found = findRuns(hay, segments);
    return found && withMarkers(text, segments, { start: hay.map[found.first], end: hay.map[found.last] + 1 });
}

/** Whether `text` shows every run of the passage, none cut by a page break (`allowed` as in matchPassage). */
export function holdsWholePassage(text: string, segments: readonly string[], allowed: (offset: number) => boolean): boolean {
    return findRuns({ ...normalizeLoose(text), allowed }, segments)?.whole ?? false;
}

export interface Box {
    left: number;
    top: number;
    right: number;
    bottom: number;
}

/** Which text items (`boxes`) lie in the SyncTeX region (a line above or below still counts: SyncTeX is coarse). */
export function itemsInRegion(boxes: readonly Box[], region: readonly Box[]): boolean[] {
    return boxes.map((r) => {
        const slack = Math.max(r.bottom - r.top, 4) * 1.5;
        return region.some((g) => r.bottom >= g.top - slack && r.top <= g.bottom + slack && r.right >= g.left && r.left <= g.right);
    });
}

/** Item index of a character offset (binary search in `starts`, see joinTextItems). */
export function itemAt(starts: readonly number[], offset: number): number {
    let lo = 0;
    let hi = starts.length - 2;
    while (lo < hi) {
        const mid = (lo + hi + 1) >> 1;
        if (starts[mid] <= offset) lo = mid;
        else hi = mid - 1;
    }
    return lo;
}

function sameLine(a: Box, b: Box): boolean {
    const overlap = Math.min(a.bottom, b.bottom) - Math.max(a.top, b.top);
    const height = Math.min(a.bottom - a.top, b.bottom - b.top);
    const gap = Math.max(a.left, b.left) - Math.min(a.right, b.right);
    return overlap >= height * 0.5 && gap <= Math.max(a.bottom - a.top, b.bottom - b.top) * 1.5;
}

/**
 * One box per line fragment: the client rects of a range (one per text item, often overlapping)
 * merged where they share a line and touch (not across a column gap), then padded by `pad`.
 */
export function mergeLineRects(rects: readonly Box[], pad = 0): Box[] {
    const sorted = rects.filter((r) => r.right > r.left && r.bottom > r.top).sort((a, b) => a.top - b.top || a.left - b.left);
    const lines: Box[] = [];
    for (const r of sorted) {
        const line = lines.find((l) => sameLine(l, r));
        if (!line) {
            lines.push({ ...r });
            continue;
        }
        line.left = Math.min(line.left, r.left);
        line.right = Math.max(line.right, r.right);
        line.top = Math.min(line.top, r.top);
        line.bottom = Math.max(line.bottom, r.bottom);
    }
    return lines.map((l) => ({ left: l.left - pad, top: l.top - pad, right: l.right + pad, bottom: l.bottom + pad }));
}
