/**
 * Finding the passages of a cited work (ADR 12 §6; backend `writing/cited_quotes.py`): from a citation
 * marker, add the work it names and search it for what backs the citing sentence. A search runs as a
 * worker job (`running`), or waits for the work's PDF (`waiting`; the requester is notified once it
 * ran). For a claim its passages become evidence proposals of the claim; otherwise the reader opens at
 * the best one with the others marked. Routes: `relatedApi.findQuotes` / `quoteSearch`; a proposal is
 * taken with `addEvidence` and dropped with `claims.dismissCitedProposal` (annotations API).
 */
import type { ProjectPaper } from "@/types";

export interface QuotePassage {
    key: string;
    score: number | null;
    page: number | null;
}

export interface QuoteSearch {
    id: number;
    status: "waiting" | "running" | "done" | "failed";
    waited: boolean;
    citing_paper_id: string;
    sentence: string;
    reference: string;
    /** The cited work (a paper of the project). */
    paper_id: string;
    claim_id: string | null;
    result: { label: string; rationale: string; passages: QuotePassage[] } | null;
    error: string | null;
}

export interface StartedSearch {
    search: QuoteSearch;
    paper: ProjectPaper;
    /** The work was added to the project's Literature just now. */
    added: boolean;
}

/** A passage proposed as evidence of a claim (members get its text; agent tokens its address). */
export interface EvidenceProposal {
    id: number;
    paper_id: string;
    paper_ref: string;
    title: string | null;
    item_key: string;
    address: string;
    score: number | null;
    reason: string;
    /** The citing sentence the search started from, `<paper ref>#s:N`. */
    cited_from: string;
    text: string | null;
    locator: { page: number; rects?: number[][] } | null;
}

/** Polls a running search until it is done, failed or waiting (or `signal` aborts); the last state. */
export async function followSearch(
    get: () => Promise<QuoteSearch>,
    first: QuoteSearch,
    opts: { signal?: AbortSignal; interval?: number; sleep?: (ms: number) => Promise<void> } = {},
): Promise<QuoteSearch> {
    const sleep = opts.sleep ?? ((ms: number) => new Promise<void>((r) => setTimeout(r, ms)));
    let s = first;
    while (s.status === "running" && !opts.signal?.aborted) {
        await sleep(opts.interval ?? 1500);
        if (opts.signal?.aborted) break;
        s = await get();
    }
    return s;
}
