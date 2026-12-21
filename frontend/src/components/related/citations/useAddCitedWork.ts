/**
 * *Add to Literature* from a reference card (ADR 12 §3, §6): the work a marker names is added by its DOI,
 * else its arXiv id, else its title (only identifiers and titles leave the house), and searched for the
 * passages that back the citing sentence. The card then shows the reference as a project paper
 * (*Open*) and follows the search with a notice: searching, no PDF yet (the requester is notified once
 * it ran), the passages proposed to the claim, nothing found, or failed. Found without a claim, the
 * caller opens the reader at the best passage (`follow` resolves to it).
 */
import { onScopeDispose, ref } from "vue";
import { useI18n } from "vue-i18n";
import { errorText } from "@/lib/api";
import { followSearch, type QuoteSearch } from "@/lib/citedQuotes";
import { identifiable, type PaperReference } from "@/lib/paperCitations";
import { useRelated } from "../context";
import { useRelatedStore } from "../store";
import { forgetCitations, type ReferenceCardShown } from "./useReferenceCard";

/** A line under a card's entry about its search. */
export interface CardNotice {
    paperId: string;
    refKey: string;
    text: string;
    tone: "muted" | "error";
}

/** Found passages without a claim: where the reader opens (the best) and what it marks too. */
export interface FoundPassages {
    paperId: string;
    best: string;
    also: string[];
}

type NoticeAt = { paperId: string; refKey: string };

export function useAddCitedWork() {
    const { t } = useI18n();
    const ctx = useRelated();
    const store = useRelatedStore();
    /** The reference key being added. */
    const adding = ref<string | null>(null);
    const error = ref<string | null>(null);
    const notice = ref<CardNotice | null>(null);
    const stop = new AbortController();
    onScopeDispose(() => stop.abort());

    const say = (at: NoticeAt, text: string, tone: CardNotice["tone"] = "muted") => void (notice.value = { ...at, text, tone });

    function outcome(at: NoticeAt, s: QuoteSearch): FoundPassages | null {
        const passages = s.result?.passages ?? [];
        if (s.status === "waiting") say(at, t("library.citations.quotes.waiting"));
        else if (s.status === "running") say(at, t("library.citations.quotes.searching"));
        else if (s.status === "failed") say(at, t("library.citations.quotes.failed", { detail: s.error ?? "" }), "error");
        else if (!passages.length) say(at, t("library.citations.quotes.none"));
        else if (s.claim_id) say(at, t("library.citations.quotes.proposed", { n: passages.length }, passages.length));
        else {
            notice.value = null;
            return { paperId: s.paper_id, best: passages[0].key, also: passages.slice(1).map((p) => p.key) };
        }
        return null;
    }

    /** Follows a started search to its end; the passages to open when found without a claim. */
    async function follow(at: NoticeAt, first: QuoteSearch): Promise<FoundPassages | null> {
        const api = ctx.api.value;
        outcome(at, first);
        if (!api || first.status !== "running") return null;
        try {
            const last = await followSearch(() => api.quoteSearch(first.id), first, { signal: stop.signal });
            return stop.signal.aborted ? null : outcome(at, last);
        } catch (err) {
            say(at, t("library.citations.quotes.failed", { detail: errorText(err) }), "error");
            return null;
        }
    }

    /** Adds the work and starts its search: the card with the reference now matched, and the search. */
    async function add(shown: ReferenceCardShown, r: PaperReference): Promise<{ card: ReferenceCardShown; search: QuoteSearch } | null> {
        const api = ctx.api.value;
        const project = ctx.projectId.value;
        if (!api || !project || !identifiable(r.reference) || adding.value) return null;
        adding.value = r.key;
        error.value = null;
        notice.value = null;
        try {
            const res = await api.findQuotes(shown.paperId, r.key, shown.sentence, shown.claimId);
            store.upsert(res.paper);
            if (res.added) forgetCitations(project);
            const p = res.paper;
            const how = r.reference.doi ? "doi" : r.reference.arxiv ? "arxiv" : "title";
            const match = { paper_id: p.id, ref: p.ref, title: p.title ?? "", year: p.year ?? null, how } as const;
            const card = { ...shown, references: shown.references.map((x) => (x.key === r.key ? { ...x, match } : x)) };
            return { card, search: res.search };
        } catch (err) {
            error.value = t("library.citations.addFailed", { detail: errorText(err) });
            return null;
        } finally {
            adding.value = null;
        }
    }

    return { adding, error, notice, add, follow };
}
