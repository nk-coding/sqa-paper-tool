/**
 * What a citation's card says about the cited paper, wherever it is shown: the editor's hover over a
 * `\cite` key (Monaco markdown, hover.ts) and the card over a citation in the manuscript PDF
 * (CiteCard.vue). One reading of the bibliography entry for both.
 */
import { authorsText, type BibEntry } from "./project";

export interface CiteCardData {
    key: string;
    /** False: the key is not in the project's bibliography (no other field is set then). */
    known: boolean;
    title: string;
    /** Authors · year · venue (the parts there are). */
    meta: string;
    /** The project paper behind the entry ("open in Literature"), or null for a plain .bib entry. */
    paperRef: string | null;
}

export function citeCardOf(key: string, entry: BibEntry | undefined): CiteCardData {
    if (!entry) return { key, known: false, title: "", meta: "", paperRef: null };
    const meta = [authorsText(entry.authors), entry.year, entry.venue].filter(Boolean).join(" · ");
    return { key, known: true, title: entry.title ?? key, meta, paperRef: entry.paper_ref };
}
