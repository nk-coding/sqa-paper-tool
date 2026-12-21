/**
 * *Add to Literature* from a reference card (ADR 12 §3): the work a marker names is added by its DOI,
 * else its arXiv id, else its title (only identifiers and titles leave the house). The card then shows
 * the reference as a project paper (*Open*); the project's citation matches are reloaded.
 */
import { ref } from "vue";
import { useI18n } from "vue-i18n";
import { errorText } from "@/lib/api";
import type { PaperReference } from "@/lib/paperCitations";
import { useRelated } from "../context";
import { useRelatedStore } from "../store";
import { forgetCitations, type ReferenceCardShown } from "./useReferenceCard";

/** What the add flow sends for a reference; `null` when it has nothing to look up. */
export function addBodyOf(r: PaperReference["reference"]): { identifier: string } | { title: string } | null {
    if (r.doi) return { identifier: r.doi };
    if (r.arxiv) return { identifier: `arXiv:${r.arxiv}` };
    const title = r.title?.trim();
    return title ? { title } : null;
}

export function useAddCitedWork() {
    const { t } = useI18n();
    const ctx = useRelated();
    const store = useRelatedStore();
    /** The reference key being added. */
    const adding = ref<string | null>(null);
    const error = ref<string | null>(null);

    /** Adds the work; resolves to the card with the reference now matched, or `null` on failure. */
    async function add(shown: ReferenceCardShown, r: PaperReference): Promise<ReferenceCardShown | null> {
        const api = ctx.api.value;
        const project = ctx.projectId.value;
        const body = addBodyOf(r.reference);
        if (!api || !project || !body || adding.value) return null;
        adding.value = r.key;
        error.value = null;
        try {
            const res = await api.add(body);
            store.upsert(res.paper);
            forgetCitations(project);
            const p = res.paper;
            const how = r.reference.doi ? "doi" : r.reference.arxiv ? "arxiv" : "title";
            const match = { paper_id: p.id, ref: p.ref, title: p.title ?? "", year: p.year ?? null, how } as const;
            return { ...shown, references: shown.references.map((x) => (x.key === r.key ? { ...x, match } : x)) };
        } catch (err) {
            error.value = t("library.citations.addFailed", { detail: errorText(err) });
            return null;
        } finally {
            adding.value = null;
        }
    }

    return { adding, error, add };
}
