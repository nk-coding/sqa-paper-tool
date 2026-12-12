/**
 * Substring search that ignores what the two sides could never agree on:
 * whitespace and hyphenation.
 *
 * It exists because the texts matched here were never written to line up
 * character for character. A PDF text layer concatenates its items without any
 * separator ("betrug480 MPa") and German reports hyphenate across line breaks
 * ("Zug-festigkeit"), while a quoted passage was cleaned for reading — lines
 * joined, hyphenation repaired (see lib/quotes). An exact search between the two
 * finds nothing; a search over their letters finds the passage.
 *
 * Offsets come back in the *original* string, so a caller can go on working with
 * the untouched text (the PDF painter maps them onto text items, the chat jump
 * onto DOM text nodes).
 */

/** A match as a half-open character range `[start, end)` in the original text. */
export interface LooseMatch {
    start: number;
    end: number;
}

/** Characters that carry no meaning for the comparison: whitespace, every
 *  flavour of hyphen or dash a line break may have left behind, and every
 *  flavour of quotation mark — a text layer keeps the typographic „…“ a
 *  reading may have straightened, and the other way round; LaTeX source
 *  writes them as ``…'' (backticks), which the PDF shows as “…”. */
const SKIP = /[\s­‐-―−\-"'`´‚-‟‘’«»‹›]/;

/**
 * The comparable form of `text` — compatibility-normalised, lowercased,
 * without skippable characters — plus, per character of that form, the index
 * it came from in `text`. (Neither `normalize` nor `toLowerCase` is
 * length-preserving for every character, so the map is built per produced
 * character rather than assumed 1:1.)
 */
export function normalizeLoose(text: string): { norm: string; map: number[] } {
    const map: number[] = [];
    let norm = "";
    for (let i = 0; i < text.length; i++) {
        const ch = text[i];
        if (SKIP.test(ch)) continue;
        // NFKC first: a text layer keeps the ligature "ﬁ" that a reading
        // spells "fi", and the two must compare equal.
        const low = ch.normalize("NFKC").toLowerCase();
        norm += low;
        for (let k = 0; k < low.length; k++) map.push(i);
    }
    return { norm, map };
}

/**
 * Every non-overlapping occurrence of `needle` in `text`, compared loosely. A
 * match spans from the first to the last matching character in the original —
 * the whitespace it skipped over is inside the range, which is what a highlight
 * wants.
 *
 * A needle that normalizes to almost nothing (punctuation, a single letter)
 * is refused rather than painted all over the page.
 */
export function findLoose(text: string, needle: string): LooseMatch[] {
    const { norm: pin } = normalizeLoose(needle);
    if (pin.length < 3) return [];
    const { norm: hay, map } = normalizeLoose(text);
    const matches: LooseMatch[] = [];
    let from = 0;
    for (;;) {
        const at = hay.indexOf(pin, from);
        if (at === -1) break;
        matches.push({ start: map[at], end: map[at + pin.length - 1] + 1 });
        from = at + pin.length;
    }
    return matches;
}
