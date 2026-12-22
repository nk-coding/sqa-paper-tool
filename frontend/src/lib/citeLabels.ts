/**
 * How the compiled manuscript PDF cites each paper: "[10]", "[Knu84]", "Smith et al., 2020"
 * (docs/develop/compile.md, "Citation labels"). LaTeX wrote the labels; the backend reads them from the
 * build (`GET …/cite-labels`, builds/cite_labels.py). Wherever a paper stands beside the manuscript,
 * `CiteLabel` shows its label. The open project's session feeds the store: again after every build with a PDF.
 */
import { defineStore } from "pinia";
import { shallowRef } from "vue";

export interface CiteLabels {
    /** The build whose PDF prints them; null: no PDF yet, or one from before labels were kept. */
    build: number | null;
    /** Cite key → printed label. */
    labels: Record<string, string>;
    /** Project paper id → its cite keys. */
    papers: Record<string, string[]>;
}

/** "[2]" before "[10]", "[Ada20]" before "[Knu84]". */
const LABEL_ORDER = new Intl.Collator("en", { numeric: true });

const NONE: CiteLabels = { build: null, labels: {}, papers: {} };

export const useCiteLabelsStore = defineStore("citeLabels", () => {
    const data = shallowRef<CiteLabels>(NONE);
    let asked = 0;

    /** Load the labels; a late answer never replaces a later one, a failure keeps what is shown. */
    async function load(fetchLabels: () => Promise<CiteLabels>): Promise<void> {
        const mine = ++asked;
        try {
            const next = await fetchLabels();
            if (mine === asked) data.value = next;
        } catch {
            // the labels are an aid: the page works without them
        }
    }

    /** Another project (or none): its labels are not known yet. */
    function reset(): void {
        asked++;
        data.value = NONE;
    }

    const ofKey = (key: string): string | null => data.value.labels[key] ?? null;
    /** The paper's label: of the first of its keys the PDF cites. */
    function ofPaper(paperId: string | null | undefined): string | null {
        for (const key of (paperId && data.value.papers[paperId]) || []) {
            const label = ofKey(key);
            if (label) return label;
        }
        return null;
    }
    /** `papers` in the order of their labels; those the PDF does not cite follow, in the order they came. */
    function inOrder<P extends { id: string }>(papers: readonly P[]): P[] {
        const labelled = papers.map((paper) => ({ paper, label: ofPaper(paper.id) }));
        const cited = labelled.flatMap(({ paper, label }) => (label ? [{ paper, label }] : []));
        cited.sort((a, b) => LABEL_ORDER.compare(a.label, b.label));
        return [...cited, ...labelled.filter((x) => !x.label)].map((x) => x.paper);
    }
    /** The PDF's labels are known, so a paper without one is not cited in it. */
    const known = () => data.value.build !== null && Object.keys(data.value.labels).length > 0;

    return { data, load, reset, ofKey, ofPaper, inOrder, known };
});
