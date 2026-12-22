/**
 * The related work of one project: its papers, adding them
 * (identifier, title, PDF, BibTeX) with the reuse lookup, the reader routes
 * (structure, items, crops, PDF, in-paper search) and the hybrid search over
 * all of the project's papers. Guests of a share link pass their {@link ShareAuth}.
 */
import { ApiError, apiUrl, normaliseStructure, type RawStructure } from "@/lib/api";
import { shareQuery, writingRequest, type ShareAuth } from "@/lib/writing/http";
import type { PaperBibtex } from "@/components/related/bibtexEntry";
import type { PaperCitations } from "@/lib/paperCitations";
import type { QuoteSearch, StartedSearch } from "@/lib/citedQuotes";
import type {
    AddedPaper, BibMovePlan, BibMoveResult, BibtexPreview, BibtexProblem, Item, PaperLookup, PaperState, ProjectPaper, RelatedHit, RelatedState, TextBlock,
} from "@/types";

const enc = encodeURIComponent;

/** The project's view of a paper state (`registered` = no PDF yet = the former "wanted"). */
export function relatedState(state: PaperState): RelatedState {
    if (state === "ready") return "ready";
    if (state === "failed") return "failed";
    if (state === "registered") return "missing";
    return "processing";
}

/**
 * What POST …/papers/bibtex/import answers (`bibtex.commit`): `added` = entries linked to the
 * project, `created` = those of them that needed a new store paper (a subset, not more entries),
 * `skipped` = entries left out, `problems` = what the file's reader could not take as written.
 */
export type BibtexImportCounts = { added: number; created: number; skipped: number; problems?: BibtexProblem[] };

/** The number of imported entries a BibTeX import reports to the user: every linked entry, once. */
export function importedEntries(counts: BibtexImportCounts): number {
    return counts.added;
}

/** A list row may come flat or as `{paper: {...}, key, note, …}`; both become a {@link ProjectPaper}. */
export function normaliseProjectPaper(raw: Record<string, unknown>): ProjectPaper {
    const inner = (raw.paper && typeof raw.paper === "object" ? raw.paper : {}) as Record<string, unknown>;
    const merged = { ...inner, ...raw } as Record<string, unknown>;
    delete merged.paper;
    const id = String(merged.paper_id ?? inner.id ?? merged.id);
    return {
        ...(merged as unknown as ProjectPaper),
        id,
        authors: (merged.authors as ProjectPaper["authors"]) ?? [],
        key: (merged.key ?? merged.bib_key ?? merged.bibtex_key ?? null) as string | null,
        note: (merged.note as string) ?? "",
        confidential: !!merged.confidential,
        confidential_locked: !!merged.confidential_locked,
        source: (merged.source as ProjectPaper["source"]) ?? null,
        added_at: (merged.added_at as string) ?? null,
        claim_count: Number(merged.claim_count ?? (merged.counts as { claims?: number } | undefined)?.claims ?? 0),
    };
}

function listOf(raw: unknown): Record<string, unknown>[] {
    if (Array.isArray(raw)) return raw;
    const o = raw as { items?: unknown[]; papers?: unknown[] } | null;
    return (o?.items ?? o?.papers ?? []) as Record<string, unknown>[];
}

function added(raw: Record<string, unknown>): AddedPaper {
    const paper = raw.paper && typeof raw.paper === "object" && "id" in (raw.paper as object) && !("paper_id" in raw)
        ? (raw.paper as Record<string, unknown>) : raw;
    return { paper: normaliseProjectPaper(paper), reused: !!raw.reused, already: !!raw.already };
}

function hitsOf(raw: unknown): RelatedHit[] {
    const list = Array.isArray(raw) ? raw : ((raw as { hits?: unknown[] } | null)?.hits ?? []);
    return (list as Record<string, unknown>[]).map((h) => ({
        ...(h as unknown as RelatedHit),
        key: String(h.key ?? h.item_key ?? ""),
        text: String(h.text ?? h.snippet ?? ""),
        kind: (h.kind as RelatedHit["kind"]) ?? null,
        label: (h.label as string) ?? null,
        locator: (h.locator as RelatedHit["locator"]) ?? null,
    }));
}

/** SHA-256 of a file as hex (the reuse lookup of a PDF before uploading it). */
export async function sha256Hex(file: Blob): Promise<string | null> {
    if (!globalThis.crypto?.subtle) return null;
    const digest = await crypto.subtle.digest("SHA-256", await file.arrayBuffer());
    return [...new Uint8Array(digest)].map((b) => b.toString(16).padStart(2, "0")).join("");
}

/** What the add field holds: an identifier the backend can resolve, or a title to search for. */
export function identifierLike(text: string): boolean {
    const s = text.trim();
    return /^(doi:|arxiv:|sqa:|https?:\/\/)/i.test(s)
        || /^10\.\d{4,9}\/\S+$/.test(s)
        || /^\d{4}\.\d{4,5}(v\d+)?$/.test(s)
        || /^[a-z-]+(\.[A-Z]{2})?\/\d{7}(v\d+)?$/.test(s);
}

export function relatedApi(projectId: string, auth: ShareAuth | null = null) {
    const base = `/projects/${enc(projectId)}`;
    const papers = `${base}/papers`;
    const req = <T>(path: string, opts = {}) => writingRequest<T>(path, opts, auth);
    const direct = (path: string, query?: Record<string, string | number | undefined>) => {
        const url = apiUrl(path, query);
        const share = shareQuery(auth);
        return share ? url + (url.includes("?") ? "&" : "?") + share : url;
    };
    return {
        list: () => req<unknown>(papers).then((r) => listOf(r).map(normaliseProjectPaper)),
        get: (paperId: string) => req<Record<string, unknown>>(`${papers}/${enc(paperId)}`).then(normaliseProjectPaper),
        /** Register or link by DOI / arXiv id / URL, by title (metadata search), or link the stored PDF of `sha256`. */
        add: (body: { identifier?: string; title?: string; sha256?: string }) =>
            req<Record<string, unknown>>(papers, { body }).then(added),
        upload: (file: File, opts: { paperId?: string } = {}) => {
            const form = new FormData();
            form.append("file", file);
            if (opts.paperId) form.append("paper_id", opts.paperId);
            return req<Record<string, unknown>>(`${papers}/upload`, { body: form }).then(added);
        },
        /** Is it already in the house (non-confidential somewhere, or here)? An identifier may be a title. */
        lookup: (body: { identifier?: string; sha256?: string }) =>
            req<PaperLookup>(`${papers}/lookup`, { body }).catch((e: unknown) => {
                if (e instanceof ApiError && (e.status === 404 || e.status === 422)) return { exists: false, paper: null };
                throw e;
            }),
        /** Un-flagging confidential needs `confirm: true` (after `confirmUnflag`; ADR 3 §3). */
        update: (paperId: string, patch: { confidential?: boolean; confirm?: boolean; note?: string }) =>
            req<Record<string, unknown>>(`${papers}/${enc(paperId)}`, { method: "PATCH", body: patch }).then(normaliseProjectPaper),
        remove: (paperId: string) => req<void>(`${papers}/${enc(paperId)}`, { method: "DELETE" }),
        bibtexPreview: (text: string) => req<BibtexPreview>(`${papers}/bibtex/preview`, { body: { text } }),
        bibtexImport: (text: string, keys: string[]) =>
            req<BibtexImportCounts>(`${papers}/bibtex/import`, { body: { text, keys } }),
        /** *Move to Literature* of a project .bib file: what it would do, then the move of `keys`. */
        bibMovePlan: (fileId: string) => req<BibMovePlan>(`${base}/bib/move/${enc(fileId)}`),
        bibMove: (fileId: string, keys: string[], addToBibliography: boolean) =>
            req<BibMoveResult>(`${base}/bib/move/${enc(fileId)}`, { body: { keys, add_to_bibliography: addToBibliography } }),
        /** A paper's citation markers with their boxes and its references with their project match (ADR 12). */
        citations: (paperId: string) => req<PaperCitations>(`${papers}/${enc(paperId)}/citations`),
        /**
         * Add the work reference `refKey` of `paperId` names (when the project lacks it) and search it for
         * what backs sentence `sentence` (ADR 12 §6); for `claimId` the passages become its proposals.
         */
        findQuotes: (paperId: string, refKey: string, sentence: string, claimId: string | null) =>
            req<Omit<StartedSearch, "paper"> & { paper: Record<string, unknown> }>(`${papers}/${enc(paperId)}/references/${enc(refKey)}/quotes`, {
                body: { sentence, claim_id: claimId ?? undefined },
            }).then((r) => ({ ...r, paper: normaliseProjectPaper(r.paper) })),
        quoteSearch: (id: number) => req<QuoteSearch>(`${base}/quote-searches/${id}`),
        /** The paper's entry as in sqa-refs.bib (or its user .bib entry); saving is for editors. */
        paperBibtex: (paperId: string) => req<PaperBibtex>(`${papers}/${enc(paperId)}/bibtex`),
        savePaperBibtex: (paperId: string, text: string, renameCitations = false) =>
            req<PaperBibtex>(`${papers}/${enc(paperId)}/bibtex`, { method: "PUT", body: { text, rename_citations: renameCitations } }),

        structure: (paperId: string) =>
            req<RawStructure>(`${papers}/${enc(paperId)}/structure`).then(normaliseStructure),
        item: (paperId: string, key: string) => req<Item>(`${papers}/${enc(paperId)}/items/${enc(key)}`),
        /** The paper as reflowed text (the phone reader's Text view; members only). */
        text: (paperId: string) => req<{ blocks: TextBlock[] }>(`${papers}/${enc(paperId)}/text`).then((r) => r.blocks),
        search: (paperId: string, q: string) =>
            req<{ hits: Item[] }>(`${papers}/${enc(paperId)}/search`, { query: { q } }).then((r) => r.hits),
        /** URL of the PDF itself (Range-capable) — hand it to pdf.js. */
        pdfUrl: (paperId: string) => direct(`${papers}/${enc(paperId)}/pdf`),
        /** Image of a figure / table / equation item. */
        itemImageUrl: (paperId: string, key: string) => direct(`${papers}/${enc(paperId)}/items/${enc(key)}/image`),
        /** Hybrid search over all of the project's papers. */
        searchAll: (q: string, k = 30) => req<unknown>(`${base}/related/search`, { query: { q, k } }).then(hitsOf),
    };
}

export type RelatedApi = ReturnType<typeof relatedApi>;

/** The project paper a ref / DOI / arXiv id names (agent addresses, `\cite` hovers), or null. */
export function findPaper(papers: ProjectPaper[], ref: string): ProjectPaper | null {
    const r = ref.trim().toLowerCase().replace(/^(doi|arxiv):/, "");
    return papers.find((p) =>
        p.id === ref || p.ref.toLowerCase() === ref.trim().toLowerCase() || p.key === ref
        || (!!p.doi && p.doi.toLowerCase() === r) || (!!p.arxiv_id && p.arxiv_id.toLowerCase() === r),
    ) ?? null;
}
