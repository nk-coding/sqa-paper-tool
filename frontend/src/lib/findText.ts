/**
 * Find in page, the pure part: where a query occurs in the text of a viewer. The text is the
 * viewer's text nodes joined (`TextPiece`: each node and where it starts in the joined string), so a
 * match may run across inline elements (a web page's sentence spans, a highlighted word). Matching
 * ignores case and is literal (no patterns); matches do not overlap.
 */

export interface TextPiece<N = Text> {
    node: N;
    /** Offset of the node's first character in the joined text. */
    start: number;
}

export interface TextMatch {
    start: number;
    end: number;
}

/** Lower case that keeps every character's place (a few letters lower to two; those stay as they are). */
export function foldCase(text: string): string {
    let out = "";
    for (const c of text) {
        const l = c.toLowerCase();
        out += l.length === c.length ? l : c;
    }
    return out;
}

/** Every place `query` occurs in `text`, case ignored, left to right, without overlaps. */
export function findAll(text: string, query: string): TextMatch[] {
    const q = foldCase(query.trim());
    if (!q) return [];
    const hay = foldCase(text);
    const out: TextMatch[] = [];
    for (let i = hay.indexOf(q); i >= 0; i = hay.indexOf(q, i + q.length)) out.push({ start: i, end: i + q.length });
    return out;
}

/** The node and offset inside it of position `at` of the joined text (`end`: a match's end, which
 *  belongs to the node before when it falls on a boundary). */
export function locate<N>(pieces: readonly TextPiece<N>[], at: number, end = false): { node: N; offset: number } | null {
    let lo = 0;
    let hi = pieces.length - 1;
    while (lo < hi) {
        const mid = (lo + hi + 1) >> 1;
        const s = pieces[mid].start;
        if (s < at || (!end && s === at)) lo = mid;
        else hi = mid - 1;
    }
    const piece = pieces[lo];
    return piece ? { node: piece.node, offset: at - piece.start } : null;
}

/** 1-based position after stepping `d` from `current` through `count` matches, wrapping at both ends. */
export function stepMatch(current: number, count: number, d: 1 | -1): number {
    if (!count) return 0;
    if (!current) return d > 0 ? 1 : count;
    return ((current - 1 + d + count) % count) + 1;
}
