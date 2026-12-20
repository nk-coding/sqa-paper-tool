/**
 * Web link sources in the viewer (ADR 2 §3, §9; backend `sources/resolve/web.py` `layer_view`): the
 * extracted text layer, never the page's HTML, and the passage selectors it numbers: blocks `p:<n>`,
 * sentences `s:<n>` (numbered across the page) and sections `sec:<n>` (a heading to the next one of its
 * level or higher). Also the fetch state of `source.fetch` and a block diff of two versions.
 */
import { parseLines } from "./address";
import type { SourceFetch } from "./types";

export interface WebSentence {
    no: number;
    /** Offsets in the layer's whole text (blocks joined by a blank line). */
    start: number;
    end: number;
}

export interface WebBlock {
    no: number;
    key: string;
    /** 1–6 for a heading, 0 for a paragraph. */
    level: number;
    start: number;
    end: number;
    text: string;
    sentences: WebSentence[];
}

export interface WebSection {
    no: number;
    /** First and last block (1-based). */
    first: number;
    last: number;
}

/** `layer` of `GET …/content` without a selector (web sources only). */
export interface WebLayer {
    title: string;
    format: string | null;
    /** A code link's language (highlighting only). */
    language?: string | null;
    blocks: WebBlock[];
    sections: WebSection[];
    /** Plain text and code: the body's lines as `L` selectors count them (else null). */
    line_text?: string | null;
}

/** Whether the viewer shows a version's lines instead of its passages: a code link always, a plain-text
 *  link when the selector is a line selector (`L3-L9`, e.g. an agent's evidence). */
export function showsLines(layer: WebLayer | null, selector: string | null | undefined): boolean {
    if (layer?.line_text == null) return false;
    return layer.format === "code" || parseLines(selector) !== null;
}

export type PassageUnit = "p" | "s" | "sec";

export interface Passage {
    unit: PassageUnit;
    start: number;
    end: number;
}

const PASSAGE = /^(p|s|sec):([1-9]\d*)(?:-(?:\1:)?([1-9]\d*))?$/;

export function parsePassage(selector: string | null | undefined): Passage | null {
    const m = PASSAGE.exec(String(selector ?? "").trim());
    if (!m) return null;
    const a = Number(m[2]);
    const b = Number(m[3] ?? m[2]);
    if (m[1] === "sec" && a !== b) return null;
    return { unit: m[1] as PassageUnit, start: Math.min(a, b), end: Math.max(a, b) };
}

/** The canonical selector (`s:4`, `s:4-6`, `p:2`, `sec:3`), as `sources/address.py` spells it. */
export function passageSelector(unit: PassageUnit, a: number, b: number = a): string {
    const [lo, hi] = a <= b ? [a, b] : [b, a];
    return unit === "sec" || lo === hi ? `${unit}:${lo}` : `${unit}:${lo}-${hi}`;
}

/** The section that a heading block opens (`sec:<n>`), or null for a paragraph. */
export function sectionOfHeading(layer: WebLayer, blockNo: number): WebSection | null {
    return layer.sections.find((s) => s.first === blockNo) ?? null;
}

/** What a selector marks: whole blocks and single sentences (by number), and the first block to show. */
export interface WebMarks {
    blocks: Set<number>;
    sentences: Set<number>;
    first: number | null;
}

function range(a: number, b: number): number[] {
    return Array.from({ length: Math.max(0, b - a + 1) }, (_, i) => a + i);
}

export function passageMarks(layer: WebLayer | null, selector: string | null | undefined): WebMarks {
    const none: WebMarks = { blocks: new Set(), sentences: new Set(), first: null };
    const p = parsePassage(selector);
    if (!layer || !p) return none;
    if (p.unit === "s") {
        const hit = layer.blocks.find((b) => b.sentences.some((s) => s.no >= p.start && s.no <= p.end));
        return { blocks: new Set(), sentences: new Set(range(p.start, p.end)), first: hit?.no ?? null };
    }
    const span = p.unit === "sec" ? layer.sections[p.start - 1] : { first: p.start, last: p.end };
    if (!span || span.first > layer.blocks.length) return none;
    const blocks = range(span.first, Math.min(span.last, layer.blocks.length));
    return { blocks: new Set(blocks), sentences: new Set(), first: blocks[0] ?? null };
}

/** One run of text inside a block: a sentence (`no`) or the text between sentences (`no` null). */
export interface WebPiece {
    no: number | null;
    text: string;
}

/** A block cut into its sentences (offsets are page-wide, the block's text starts at `block.start`). */
export function blockPieces(block: WebBlock): WebPiece[] {
    const out: WebPiece[] = [];
    let at = 0;
    for (const s of block.sentences) {
        const from = s.start - block.start;
        const to = s.end - block.start;
        if (from > at) out.push({ no: null, text: block.text.slice(at, from) });
        out.push({ no: s.no, text: block.text.slice(Math.max(from, at), to) });
        at = Math.max(at, to);
    }
    if (at < block.text.length) out.push({ no: null, text: block.text.slice(at) });
    return out;
}

/**
 * The selector of a text selection between two points: sentence numbers (`s:a-b`) when both ends sit
 * in sentences, else the blocks they sit in (`p:a-b`); null when an end is outside the text.
 */
export function selectionSelector(
    from: { block: number | null; sentence: number | null },
    to: { block: number | null; sentence: number | null },
): string | null {
    if (from.sentence !== null && to.sentence !== null) return passageSelector("s", from.sentence, to.sentence);
    if (from.block !== null && to.block !== null) return passageSelector("p", from.block, to.block);
    return null;
}

/** Fetch states while the worker has the link: the viewer polls the source until they end. */
export function fetchPending(fetch: SourceFetch | null | undefined): boolean {
    return !!fetch && (fetch.state === "queued" || fetch.state === "fetching");
}

const FETCH_CODES = new Set(["refused", "pdf", "unsupported", "too_large", "timeout", "http", "failed", "disabled"]);

/** i18n key of a failed fetch's reason (`sources.web.error.<code>`; unknown codes: `failed`). */
export function fetchErrorKey(fetch: SourceFetch | null | undefined): string {
    const code = fetch?.code ?? "failed";
    return `sources.web.error.${FETCH_CODES.has(code) ? code : "failed"}`;
}

/** The host of a URL for display (the URL itself when it does not parse). */
export function urlHost(url: string | null | undefined): string {
    try {
        return new URL(String(url ?? "")).host || String(url ?? "");
    } catch {
        return String(url ?? "");
    }
}

/** One row of a block diff: kept, removed (only in the older version) or added (only in the newer). */
export interface BlockDiffRow {
    op: "same" | "removed" | "added";
    level: number;
    text: string;
    /** Block number in the older (`from`) and newer (`to`) version, where it exists. */
    from: number | null;
    to: number | null;
}

type DiffBlock = Pick<WebBlock, "no" | "level" | "text">;

/** Longest common subsequence of the blocks' texts (blocks are few: pages, not books). */
function lcsTable(a: DiffBlock[], b: DiffBlock[]): Uint32Array[] {
    const t = Array.from({ length: a.length + 1 }, () => new Uint32Array(b.length + 1));
    for (let i = a.length - 1; i >= 0; i--) {
        for (let j = b.length - 1; j >= 0; j--) {
            t[i][j] = a[i].text === b[j].text ? t[i + 1][j + 1] + 1 : Math.max(t[i + 1][j], t[i][j + 1]);
        }
    }
    return t;
}

/** Common prefix and suffix first, the LCS over what is left (capped; past it, removed then added). */
export function blockDiff(a: DiffBlock[], b: DiffBlock[], maxCells = 4_000_000): BlockDiffRow[] {
    const same = (x: DiffBlock, y: DiffBlock): BlockDiffRow => ({ op: "same", level: y.level, text: y.text, from: x.no, to: y.no });
    const gone = (x: DiffBlock): BlockDiffRow => ({ op: "removed", level: x.level, text: x.text, from: x.no, to: null });
    const added = (y: DiffBlock): BlockDiffRow => ({ op: "added", level: y.level, text: y.text, from: null, to: y.no });
    let head = 0;
    while (head < a.length && head < b.length && a[head].text === b[head].text) head++;
    let tail = 0;
    while (tail < a.length - head && tail < b.length - head && a[a.length - 1 - tail].text === b[b.length - 1 - tail].text) tail++;
    const midA = a.slice(head, a.length - tail);
    const midB = b.slice(head, b.length - tail);
    const middle: BlockDiffRow[] = [];
    if ((midA.length + 1) * (midB.length + 1) > maxCells) {
        middle.push(...midA.map(gone), ...midB.map(added));
    } else {
        const t = lcsTable(midA, midB);
        let i = 0;
        let j = 0;
        while (i < midA.length || j < midB.length) {
            if (i < midA.length && j < midB.length && midA[i].text === midB[j].text) middle.push(same(midA[i++], midB[j++]));
            else if (i < midA.length && (j >= midB.length || t[i + 1][j] >= t[i][j + 1])) middle.push(gone(midA[i++]));
            else middle.push(added(midB[j++]));
        }
    }
    const prefix = a.slice(0, head).map((x, k) => same(x, b[k]));
    const suffix = a.slice(a.length - tail).map((x, k) => same(x, b[b.length - tail + k]));
    return [...prefix, ...middle, ...suffix];
}

/** The blocks a selector touches (a sentence marks the block it sits in): what a diff marks. */
export function passageBlocks(layer: WebLayer | null, selector: string | null | undefined): Set<number> {
    const m = passageMarks(layer, selector);
    if (!layer || !m.sentences.size) return m.blocks;
    return new Set(layer.blocks.filter((b) => b.sentences.some((s) => m.sentences.has(s.no))).map((b) => b.no));
}
