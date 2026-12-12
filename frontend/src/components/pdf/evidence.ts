import { findLoose, normalizeLoose, type LooseMatch } from "./looseMatch";

/**
 * Where the sentences a claim rests on stand on one page.
 *
 * A citation's `quote` comes from the backend's own text extraction (PDFium),
 * not typed against this pdf.js text layer, so a sentence may differ from the
 * layer in a character or two — a ligature spelled out, a line-break hyphen
 * repaired, whitespace the layer glued away.
 * The loose match absorbs the first kinds; for the rest a sentence that does
 * not match whole is tried in runs of {@link RUN_WORDS} words, and every run
 * found is painted. Most of the sentence lit is still the sentence.
 *
 * Each needle is taken ONCE, at its first place on the page: a sentence stands
 * in a report once, and a run that also turns up elsewhere is not evidence
 * there.
 */

/** Words per run when a sentence does not match whole. */
export const RUN_WORDS = 6;
/** A run shorter than this (compared loosely) is too common to paint alone. */
export const RUN_MIN_CHARS = 20;

function runsOf(sentence: string): string[] {
    const words = sentence.split(/\s+/).filter(Boolean);
    const out: string[] = [];
    for (let i = 0; i < words.length; i += RUN_WORDS) {
        let run = words.slice(i, i + RUN_WORDS);
        // A short tail joins the run before it rather than standing alone.
        if (run.length < RUN_WORDS / 2 && out.length) {
            out[out.length - 1] = `${out[out.length - 1]} ${run.join(" ")}`;
            break;
        }
        out.push(run.join(" "));
        run = [];
    }
    return out.filter((r) => normalizeLoose(r).norm.length >= RUN_MIN_CHARS);
}

/** The ranges of `text` to paint for `sentences`, in page order. Empty when
 *  none of them stands on this page. */
export function findEvidence(text: string, sentences: readonly string[]): LooseMatch[] {
    const found: LooseMatch[] = [];
    for (const sentence of sentences) {
        const whole = findLoose(text, sentence)[0];
        if (whole) {
            found.push(whole);
            continue;
        }
        for (const run of runsOf(sentence)) {
            const at = findLoose(text, run)[0];
            if (at) found.push(at);
        }
    }
    found.sort((a, b) => a.start - b.start);
    // Neighbouring runs of one sentence overlap nothing but may touch; merge so
    // one sentence paints as one stretch.
    const merged: LooseMatch[] = [];
    for (const m of found) {
        const last = merged[merged.length - 1];
        if (last && m.start <= last.end + 2) last.end = Math.max(last.end, m.end);
        else merged.push({ ...m });
    }
    return merged;
}

/** How a focus request was found on a page. */
export type QuoteHitKind = "quote" | "terms" | "none";

export interface QuoteHits {
    kind: QuoteHitKind;
    ranges: LooseMatch[];
}

/**
 * A backend quote as a needle: without the ellipses that mark where it was cut
 * (`…`, `...`, `[…]`) and without surrounding quotation marks.
 */
export function cleanQuote(quote: string): string {
    return quote
        .replace(/\[(?:…|\.\.\.)\]/g, " ")
        .replace(/^[\s…."'„“”‚‘’«»]+/, "")
        .replace(/(?:\s*(?:…|\.\.\.))+\s*$/, "")
        .replace(/[\s"'„“”‚‘’«»]+$/, "")
        .trim();
}

/**
 * Where to highlight a citation on one page, in order of preference:
 * the quote (loosely, whole or in runs of words) → every occurrence of the
 * `matches` terms → nothing (the caller just jumps to the page).
 */
export function locateQuote(
    text: string,
    quote?: string | null,
    terms?: readonly string[] | null,
): QuoteHits {
    const needle = quote ? cleanQuote(quote) : "";
    if (needle) {
        const sentences = needle.split(/(?<=[.!?])\s+(?=\p{Lu})/u).filter((s) => s.trim());
        const found = findEvidence(text, sentences.length > 1 ? [needle, ...sentences] : [needle]);
        if (found.length) return { kind: "quote", ranges: found };
    }
    const seen = new Set<string>();
    const hits: LooseMatch[] = [];
    for (const term of terms ?? []) {
        const key = normalizeLoose(term).norm;
        if (key.length < 3 || seen.has(key)) continue;
        seen.add(key);
        hits.push(...findLoose(text, term));
    }
    if (hits.length) {
        hits.sort((a, b) => a.start - b.start);
        const merged: LooseMatch[] = [];
        for (const m of hits) {
            const last = merged[merged.length - 1];
            if (last && m.start <= last.end) last.end = Math.max(last.end, m.end);
            else merged.push({ ...m });
        }
        return { kind: "terms", ranges: merged };
    }
    return { kind: "none", ranges: [] };
}
