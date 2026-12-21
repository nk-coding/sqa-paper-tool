/**
 * Typed client for the project's annotation routes (references, comments, claims,
 * suggestions) and the bits of its related-work papers the claim cards need (pick a paper,
 * search its items, figure crops). Owner: R5. Guests of a shared project authenticate with
 * their share token (`writingRequest`), so every client is built from the editor context's auth.
 */
import { apiUrl, normaliseStructure, type RawStructure, type RequestOptions } from "@/lib/api";
import { writingRequest, type ShareAuth } from "@/lib/writing/http";
import type { Item, Page, Paper } from "@/types";
import type {
    AnchorOrigin, BibEntry, Claim, ClaimContext, ClaimKind, DecideAllResult, EvidenceCandidate, GroupLogEntry, RangeBody, ReportFormat, ReviewEntry,
    ReviewState, ScanSite, Suggestion, SuggestionStatus, Thread, UnresolvedKey, UnsupportedStatement, ValidationGroup, ValidationGroups, VerifyFilter,
    VerifyQueue,
} from "./types";

const enc = encodeURIComponent;

/** What the client needs from the editor context (a subset of `EditorContext`). */
export interface ProjectAuthSource {
    projectId: string;
    shareToken: string | null;
    guestName: { value: string | null };
}

export function createAnnotationsApi(src: ProjectAuthSource) {
    const base = `/projects/${enc(src.projectId)}`;
    const auth = (): ShareAuth => ({ shareToken: src.shareToken, guestName: src.guestName.value });
    const call = <T>(path: string, opts: RequestOptions = {}) => writingRequest<T>(`${base}${path}`, opts, auth());
    const post = <T>(path: string, body: unknown = {}) => call<T>(path, { method: "POST", body });
    const del = (path: string) => call<void>(path, { method: "DELETE" });
    /** Re-attach an annotation's anchor to a new range (or confirm its fuzzy position). */
    const put = <T>(path: string, range: RangeBody) => call<T>(path, { method: "PUT", body: range });

    return {
        refs: {
            bib: () => call<BibEntry[]>("/bib"),
            /** Gives a project paper (or a registered identifier) a key in the managed bib; `key` asks to keep a cited key. */
            add: (body: { paper_id?: string; identifier?: string; key?: string }) =>
                post<{ key: string }>("/bib/add", body),
            unresolved: () => call<UnresolvedKey[]>("/bib/unresolved"),
        },
        threads: {
            list: () => call<Thread[]>("/threads"),
            create: (range: RangeBody, body: string) => post<Thread>("/threads", { ...range, body }),
            reply: (tid: string, body: string) => post<unknown>(`/threads/${enc(tid)}/comments`, { body }),
            edit: (_tid: string, cid: string, body: string) =>
                call<Thread>(`/comments/${enc(cid)}`, { method: "PATCH", body: { body } }),
            removeComment: (_tid: string, cid: string) => del(`/comments/${enc(cid)}`),
            resolve: (tid: string) => post<Thread>(`/threads/${enc(tid)}/resolve`),
            reopen: (tid: string) => post<Thread>(`/threads/${enc(tid)}/reopen`),
            reanchor: (tid: string, range: RangeBody) => put<Thread>(`/threads/${enc(tid)}/anchor`, range),
        },
        anchors: {
            /** The git snapshot showing what a comment or claim was first written about (404 `not_in_history`). */
            origin: (anchorId: string) => call<AnchorOrigin>(`/anchors/${enc(anchorId)}/origin`),
        },
        claims: {
            list: () => call<Claim[]>("/claims"),
            /** `evidence`: items attached right away (`paper` = id or ref, e.g. a dropped reader item, or a source address). */
            create: (range: RangeBody, kind?: ClaimKind, citeKeys?: string[], evidence?: { paper: string; item_key?: string }[]) =>
                post<Claim>("/claims", { ...range, kind, cite_keys: citeKeys, evidence }),
            /** What a claim on `start..end` (or the cursor) defaults to: kind, cite keys, sentence. */
            context: (fileId: string, start: number, end: number) =>
                call<ClaimContext>("/claims/context", { query: { file_id: fileId, start, end } }),
            reanchor: (id: string, range: RangeBody) => put<Claim>(`/claims/${enc(id)}/anchor`, range),
            update: (id: string, patch: { note?: string; kind?: ClaimKind; cite_keys?: string[] }) =>
                call<Claim>(`/claims/${enc(id)}`, { method: "PATCH", body: patch }),
            remove: (id: string) => del(`/claims/${enc(id)}`),
            /** `paper` = a paper (id or ref) with `itemKey`, or a source address `src:<key>[@<version>]#<selector>`. */
            addEvidence: (id: string, paper: string, itemKey?: string | null, note?: string) =>
                post<Claim>(`/claims/${enc(id)}/evidence`, { paper, item_key: itemKey || undefined, note }),
            removeEvidence: (id: string, paperId: string, itemKey: string) =>
                del(`/claims/${enc(id)}/evidence/${enc(paperId)}/${enc(itemKey)}`),
            /** Remove the item an address names (a source span matches at whatever version it is now). */
            removeEvidenceAt: (id: string, address: string) =>
                call<void>(`/claims/${enc(id)}/evidence`, { method: "DELETE", query: { address } }),
            suggestEvidence: (id: string) => post<EvidenceCandidate[]>(`/claims/${enc(id)}/suggest-evidence`),
            scan: () => call<ScanSite[]>("/claims/scan"),
            /** A person's verdict on the link (people only; agents are refused). `fingerprint`: the claim's
             *  fingerprint as the person saw it; the server answers 409 `moved` when the claim changed since. */
            review: (id: string, state: ReviewState, fingerprint: string | null | undefined, note?: string) =>
                call<Claim>(`/claims/${enc(id)}/review`, { method: "PUT", body: { state, note, fingerprint } }),
            reviewHistory: (id: string) => call<ReviewEntry[]>(`/claims/${enc(id)}/review/history`),
            /** Run the link checker on this claim now (members; "Check again now"). 409 `orphaned`: the
             *  sentence is gone, nothing to judge. */
            check: (id: string) => post<Claim>(`/claims/${enc(id)}/check`),
            /** Drop the checker's proposed evidence (taking it is `addEvidence`); it is never proposed again. */
            dismissProposal: (id: string) => post<{ claim: string; dismissed: string }>(`/claims/${enc(id)}/check/proposal/dismiss`),
            /** Drop a passage the search in a cited work proposed (ADR 12 §6); taking it is `addEvidence`. */
            dismissCitedProposal: (id: string, proposalId: number) =>
                post<void>(`/claims/${enc(id)}/proposals/${proposalId}/dismiss`),
        },
        verify: {
            queue: (filter: VerifyFilter = "all") => call<VerifyQueue>("/verify", { query: { filter } }),
            /** Just these items (an update after events), with the counts of the whole queue. */
            items: (ids: readonly string[], filter: VerifyFilter = "all") =>
                call<VerifyQueue>("/verify", { query: { filter, ids } }),
            /** Queue a check of every claim whose sentence or evidence changed. */
            checkAll: () => post<{ job_id: number | null }>("/verify/check"),
            /** Mark a passage as needing evidence (the same passage again: the existing mark). */
            markNeedsEvidence: (range: RangeBody, note = "") => post<UnsupportedStatement & { existing: boolean }>("/statements", { ...range, note }),
            /** Remove a needs-evidence mark (the text stays). */
            removeMark: (id: string) => del(`/statements/${enc(id)}`),
        },
        /** Validation groups (ADR 2): progress, managing (editors and agents), sign-off (people with the editor role). */
        groups: {
            list: () => call<ValidationGroups>("/validation-groups"),
            create: (name: string, description = "") => post<ValidationGroup>("/validation-groups", { name, description }),
            update: (id: string, patch: { name?: string; description?: string; position?: number }) =>
                call<ValidationGroup>(`/validation-groups/${enc(id)}`, { method: "PATCH", body: patch }),
            remove: (id: string) => del(`/validation-groups/${enc(id)}`),
            /** Put claims into a group (null: ungroup them). */
            assign: (claims: string[], groupId: string | null) =>
                post<{ group_id: string | null; claims: string[] }>("/validation-groups/assign", { claims, group_id: groupId }),
            /** `fingerprint`: the group's fingerprint as shown (409 `moved` when the group changed since). */
            signOff: (id: string, note: string, fingerprint: string) =>
                call<ValidationGroup>(`/validation-groups/${enc(id)}/signoff`, { method: "PUT", body: { note, fingerprint } }),
            revoke: (id: string) => call<ValidationGroup>(`/validation-groups/${enc(id)}/signoff`, { method: "DELETE" }),
            log: (id: string) => call<GroupLogEntry[]>(`/validation-groups/${enc(id)}/log`),
            /** Where the report of one group (or of all: no id) downloads from. */
            reportUrl: (format: ReportFormat, groupId?: string | null) =>
                apiUrl(`${base}/validation-groups/report`, { format, ...(groupId ? { group: groupId } : {}) }),
        },
        suggestions: {
            list: async (status: SuggestionStatus | "" = "pending") =>
                (await call<Suggestion[]>("/suggestions", { query: { status } }))
                    .map((s) => (s.replacement == null ? { ...s, replacement: "" } : s)),
            create: (range: RangeBody, replacement: string, rationale?: string, tracked?: boolean) =>
                post<Suggestion>("/suggestions", { ...range, replacement, rationale, tracked }),
            /** The author's new version of their pending change (a no-op revision withdraws it). */
            revise: (id: string, replacement: string, range?: RangeBody) =>
                call<Suggestion | { id: string; status: "withdrawn" }>(`/suggestions/${enc(id)}`, { method: "PATCH", body: { replacement, ...range } }),
            withdraw: (id: string) => del(`/suggestions/${enc(id)}`),
            /** Accept or reject every pending suggestion (of one file / one author: a user id or "agent"). */
            decideAll: (decision: "accept" | "reject", scope: { file_id?: string; author?: string } = {}) =>
                post<DecideAllResult>("/suggestions/decide-all", { decision, ...scope }),
            accept: (id: string) => post<Suggestion>(`/suggestions/${enc(id)}/accept`),
            reject: (id: string) => post<Suggestion>(`/suggestions/${enc(id)}/reject`),
            reanchor: (id: string, range: RangeBody) => put<Suggestion>(`/suggestions/${enc(id)}/anchor`, range),
        },
        /** The project's related-work papers (evidence picker, reference quick-fix). */
        papers: {
            list: (q: string, limit = 8) =>
                call<Paper[] | Page<Paper>>("/papers", { query: { q, limit } }).then((r) => (Array.isArray(r) ? r : r.items).slice(0, limit)),
            structure: (paperId: string) => call<RawStructure>(`/papers/${enc(paperId)}/structure`).then(normaliseStructure),
            search: (paperId: string, q: string) =>
                call<{ hits: Item[] }>(`/papers/${enc(paperId)}/search`, { query: { q } }).then((r) => r.hits),
            imageUrl: (paperId: string, itemKey: string) => apiUrl(`${base}/papers/${enc(paperId)}/items/${enc(itemKey)}/image`),
        },
    };
}

export type AnnotationsApi = ReturnType<typeof createAnnotationsApi>;
