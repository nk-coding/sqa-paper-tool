import type { MentionPerson } from "@/lib/notifications/mentions";
import type { CitationMarker } from "@/types";
import type { SourceLocator } from "@/lib/sources/types";
import type { EvidenceProposal } from "@/lib/citedQuotes";

/**
 * Shapes of the writing-annotation routes: references,
 * comment threads, claims and suggestions. Owner: R5 (annotations UI).
 */

/** Where an annotation sits; `rel_*` are Yjs RelativePositions (base64) when known. */
export interface Anchor {
    id: string;
    file_id: string | null;
    path: string | null;
    start: number;
    end: number;
    quote: string;
    state: "ok" | "fuzzy" | "orphaned";
    confidence: number;
    rel_start: string | null;
    rel_end: string | null;
    /** What the anchor was first placed on; never changes, not even on re-attach (docs/develop/anchors.md). */
    original_quote?: string | null;
    original_path?: string | null;
    created_at?: string | null;
}

/** The git snapshot that shows an anchor's original passage, with a few lines around it. */
export interface AnchorOrigin {
    sha: string;
    at: string;
    path: string;
    /** Line number of the first line of `before`; `passage_line` is where the passage starts. */
    first_line: number;
    passage_line: number;
    before: string;
    passage: string;
    after: string;
}

export interface Person {
    id: string;
    display_name?: string | null;
    username?: string | null;
}

export interface Comment {
    id: string;
    /** Author as a user object (or a bare id from older payloads); null for guests. */
    author: Person | string | null;
    guest_name: string | null;
    /** What it came through (ADR 3 §9): a share link (a guest, signed in or not), an agent token, or null. */
    via?: "share_link" | "token" | null;
    body: string;
    created_at: string;
    edited_at: string | null;
    /** The members the text mentions (`@username`, resolved by the server; ADR 6 §2). */
    mentions?: MentionPerson[];
}

export interface Thread {
    id: string;
    anchor: Anchor;
    created_by: Person | string | null;
    guest_name: string | null;
    created_at: string;
    resolved_at: string | null;
    comments: Comment[];
}

export const CLAIM_STATUSES = ["unchecked", "supported", "partial", "unsupported", "contradicted", "error"] as const;
export type ClaimStatus = (typeof CLAIM_STATUSES)[number];
export type ClaimKind = "citation" | "free";

/** One evidence item of a claim: a paper item or a span of a project source (ADR 2). */
export type Evidence = PaperEvidence | SourceEvidence;

export interface PaperEvidence {
    type?: "paper";
    paper_id: string;
    paper_ref: string;
    title: string | null;
    item_key: string;
    kind: string | null;
    text: string | null;
    locator: { page: number; rects?: number[][] } | null;
    file_id: string | null;
    note?: string;
    address?: string;
    added_via?: LinkVia;
    /** The project holds the paper confidentially (agent tokens get its text only as budgeted excerpts, ADR 10). */
    confidential?: boolean;
    /** The sentence's citation markers (ADR 12 §4), offsets in `text`; drawn as pills with the reference card. */
    citations?: CitationMarker[];
    /**
     * `lost`: a re-analysis of the paper's file no longer has the cited sentence; the key is `lost:<old key>`
     * (it names no item) and `text`/`locator` are what was cited.
     */
    state?: "current" | "lost";
}

/**
 * A span of one version of a project source (`src:<key>@<version>#<selector>`). It follows the source's
 * head: `prev_version`/`prev_selector` keep where it stood before a new version changed it, `lost`
 * evidence could not follow and stays pinned to its last version.
 */
export interface SourceEvidence {
    type: "source";
    address: string;
    kind: string;
    source_id: string;
    source_key: string;
    name: string;
    /** Where the source is from (repository, folder); "" when nothing was said. */
    detail?: string;
    format: string;
    path: string | null;
    /** Empty: the whole source. */
    selector: string;
    version: string;
    version_seq: number;
    version_id: string;
    locator: SourceLocator | null;
    state: "current" | "lost";
    removed: boolean;
    prev_version: string | null;
    prev_selector: string | null;
    confidential: boolean;
    note?: string;
    added_via?: LinkVia;
    added_at?: string;
    text?: string | null;
}

export function isSourceEvidence(e: Evidence): e is SourceEvidence {
    return e.type === "source";
}

/** Who made a link: a person, a guest, an agent token, the project chat agent, the checker, git. */
export type LinkVia = "user" | "guest" | "token" | "agent" | "checker" | "git";

export const REVIEW_STATES = ["unverified", "verified", "rejected"] as const;
export type ReviewState = (typeof REVIEW_STATES)[number];
/**
 * The stored state, or `changed`: reviewed, then the sentence or the evidence changed, or `orphaned`:
 * the sentence was deleted (never counted as verified; re-attach it to review it again).
 */
export type ReviewStatus = ReviewState | "changed" | "orphaned";

/** A person's verdict on a claim (shared by the project; only people set it). */
export interface ClaimReview {
    state: ReviewState;
    status: ReviewStatus;
    note: string;
    by: Person | null;
    at: string | null;
    /** In a project copy: the review in the original (ADR 3 §7), shown but never current. */
    original?: FromOriginal | null;
    /** Status `changed`: what moved on since the review (null: unknown, an older review). */
    changed?: ReviewChange;
}

/** What changed since a claim's review: its text (passage or sentence) and which evidence items. */
export interface ReviewChange {
    text: boolean | null;
    evidence: { address: string; change: "added" | "removed" | "new_version" }[] | null;
}

/** A review or sign-off made in the project a copy was made from. */
export interface FromOriginal {
    state: string;
    note: string;
    by: Person | null;
    at: string | null;
    project_id: string;
}

export const CHECK_VERDICTS = ["supports", "partly", "does_not_support", "cannot_judge"] as const;
export type CheckVerdict = (typeof CHECK_VERDICTS)[number];

/** The internal checker's last judgement of the link (rationale and quote: members only). */
export interface LinkCheck {
    verdict: CheckVerdict;
    contradicted?: boolean;
    rationale?: string;
    /** Paper items carry paper_id/paper_ref/item_key/page/rects, source spans source_key/selector/locator. */
    decisive: {
        address: string;
        paper_id?: string;
        paper_ref?: string;
        item_key?: string;
        source_key?: string;
        selector?: string;
        title?: string | null;
        page?: number | null;
        rects?: number[][];
        quote?: string | null;
    } | null;
    items: { address: string; relevant: boolean }[];
    /** Evidence the checker linked itself (addresses). */
    added: string[];
    /** The verdict before the checker added evidence. */
    previous?: CheckVerdict;
    /** The deterministic number check over cited data and evidence text (ADR 2 §6): the sentence's
     * numbers the evidence states (at the sentence's own precision) and those it does not. Present when
     * the sentence states numbers. */
    numbers?: { matched: string[]; missing: string[] };
    /** "numbers": the judge said supported, a missing number made it partly. */
    capped_by?: "numbers";
    /** For a partly claim: an item of a cited paper that, with the linked evidence, supports the sentence.
     *  The checker never adds it; people take it (add evidence) or dismiss it. Agent tokens get no
     *  quote or rationale, share-link guests no proposal. */
    proposal?: {
        address: string;
        paper_id: string;
        paper_ref: string;
        item_key: string;
        title?: string | null;
        page?: number | null;
        quote?: string | null;
        rationale?: string;
    } | null;
    /** The works the evidence sentences themselves cite (ADR 12 §8): a hint, the verdict ignores them.
     *  Agent tokens get them only without confidential evidence, guests never. */
    cites?: CheckCite[];
    /** Proposals dismissed for this claim (never proposed or attached again). */
    dismissed?: string[];
    error?: string;
    checked_at: string | null;
    /** The sentence or evidence changed since: a new check is due. */
    stale: boolean;
    /** The words of the claim the checker judged (for a citation: what it is attached to). */
    checked?: string;
}

export interface Claim {
    id: string;
    anchor: Anchor;
    kind: ClaimKind;
    cite_keys: string[];
    status: ClaimStatus;
    verdict: Record<string, unknown> | null;
    note: string;
    evidence: Evidence[];
    updated_at: string;
    /** Review and check (older payloads may lack them). */
    review?: ClaimReview;
    check?: LinkCheck | null;
    fingerprint?: string | null;
    created_via?: LinkVia;
    /** The validation group the claim belongs to (null: ungrouped). */
    group_id?: string | null;
    /** Passages the search in a cited work proposed as evidence (ADR 12 §6; none for guests). */
    proposals?: EvidenceProposal[];
}

/** A work an evidence sentence cites ("[34]" in it), as the checker names it. */
export interface CheckCite {
    /** The evidence item and its paper (the citing paper) and sentence. */
    address: string;
    paper_id: string;
    item_key: string;
    /** The marker as it reads alone ("[34]") and the reference it names. */
    marker: string;
    ref_key: string;
    /** "Smith et al., 2020". */
    name: string;
    title: string | null;
    year: number | null;
    /** The project paper it is, if any. */
    in_project: { paper_id: string; ref: string } | null;
}

/** A passage a member or an agent marked as needing evidence, not yet covered by claims with evidence
 *  (Verify queue, type `statement`, filter `unsupported`). */
export interface UnsupportedStatement {
    id: string;
    anchor: Anchor;
    sentence: string;
    /** Why, or what evidence is missing ("" = no note). */
    note: string;
    /** Who set it: a member in the browser, an agent token, the project chat. */
    written_via: "user" | "token" | "agent";
    set_by: { id: string; display_name: string } | null;
    created_at: string;
}

export interface ContextLines {
    line: number;
    end_line: number;
    lines: { no: number; text: string }[];
}

export type VerifyItem =
    | (Claim & { type: "claim"; context: ContextLines | null })
    | (UnsupportedStatement & { type: "statement"; context: ContextLines | null });

export const VERIFY_FILTERS = ["open", "unverified", "changed", "orphaned", "rejected", "verified", "disagrees", "unsupported", "all"] as const;
export type VerifyFilter = (typeof VERIFY_FILTERS)[number];
/** The Claims area's review-state select: the queue's filters but "Checker disagrees", which is a
 *  choice of the checker select there (`CheckerFilter`); the phone, without that select, keeps it. */
export const REVIEW_FILTERS = VERIFY_FILTERS.filter((f) => f !== "disagrees");
/** The Claims area's filters: the queue's (the server's) plus "citations" — the `\cite` sites no claim
 *  covers yet (GET /claims/scan), listed only, nothing created until someone asks. */
export const QUEUE_FILTERS = [...VERIFY_FILTERS, "citations"] as const;
export type QueueFilter = (typeof QUEUE_FILTERS)[number];

export interface VerifyQueue {
    items: VerifyItem[];
    counts: Record<VerifyFilter, number> & { claims: number; statements: number; done: number };
    filter: VerifyFilter;
}

/** Counts of a validation group (or of the ungrouped claims), exact like the queue's. */
export interface GroupProgress {
    total: number;
    unverified: number;
    verified: number;
    rejected: number;
    changed: number;
    /** Members whose sentence was deleted (anchor orphaned): not verifiable until re-attached. */
    orphaned: number;
    supports: number;
    partly: number;
    does_not_support: number;
    cannot_judge: number;
    pending: number;
    unsupported: number;
}

/** `changed`: signed off, then a member claim changed (derived from the group fingerprint). */
export type SignoffStatus = "none" | "signed" | "changed";

export interface ValidationGroup {
    id: string;
    name: string;
    description: string;
    position: number;
    created_via: LinkVia;
    created_at: string;
    progress: GroupProgress;
    signoff: { status: SignoffStatus; note: string; by: Person | null; at: string | null; original?: FromOriginal | null };
    /** What a sign-off attests to (name, description, members); a sign-off sends it back. */
    fingerprint: string;
}

export interface ValidationGroups {
    groups: ValidationGroup[];
    ungrouped: GroupProgress;
}

/** A member that keeps a group from its sign-off (409 answer of the sign-off route). */
export interface BlockingClaim {
    claim: string;
    status: ReviewStatus;
    path: string | null;
    sentence: string;
}

export interface GroupLogEntry {
    state: "signed" | "revoked";
    note: string;
    at: string;
    display_name: string | null;
    username: string | null;
}

export const REPORT_FORMATS = ["md", "tex", "html", "zip"] as const;
export type ReportFormat = (typeof REPORT_FORMATS)[number];

export interface ReviewEntry {
    state: ReviewState;
    note: string;
    at: string;
    user_id: string | null;
    display_name: string | null;
    username: string | null;
}

export interface EvidenceCandidate {
    paper_ref: string;
    item_key: string;
    text: string | null;
    score: number;
    locator: Evidence["locator"];
    title?: string | null;
    paper_id?: string | null;
}

/** One `\cite` site of the project (GET /claims/scan). */
export interface ScanSite {
    file_id: string;
    path: string;
    start: number;
    end: number;
    line: number;
    sentence: string;
    keys: string[];
    claim_id: string | null;
}

export type SuggestionStatus = "pending" | "accepted" | "rejected" | "stale";

export interface Suggestion {
    id: string;
    anchor: Anchor;
    replacement: string;
    /** Share-link guests (and tokens) get an agent's replacement only once a member accepted it (ADR 3
     *  §12); until then the server sends null, the client keeps "" and this flag. */
    replacement_withheld?: boolean;
    /** Null for agent tokens and guests when the project agent wrote it (it may quote related-work papers). */
    rationale: string | null;
    author_kind: "agent" | "user";
    chat_id: string | null;
    /** Optional: the chat turn that proposed it (groups "accept all of this turn"). */
    turn_id?: string | null;
    created_by: Person | string | null;
    /** The author as a user object (newer payloads; `created_by` keeps the bare id). */
    author?: Person | null;
    /** Typed with track changes on (docs/develop/track-changes.md). */
    tracked?: boolean;
    /** Last revision by its author. */
    updated_at?: string | null;
    status: SuggestionStatus;
    created_at: string;
    /** Browser only: the own tracked change the caret sits at the end of (drawn after its text). */
    caret?: boolean;
}

/** POST /suggestions/decide-all: outcomes and the ids per outcome. */
export interface DecideAllResult {
    accepted: number;
    rejected: number;
    stale: number;
    failed: number;
    ids: Record<"accepted" | "rejected" | "stale" | "failed", string[]>;
}

export interface BibEntry {
    key: string;
    paper_id: string | null;
    paper_ref: string | null;
    title: string | null;
    authors: { name: string }[] | string[] | null;
    year: number | null;
    venue: string | null;
    source: "managed" | "user";
    bib_path: string | null;
    match: "doi" | "arxiv" | "title" | null;
}

export interface UnresolvedKey {
    key: string;
    sites: { path: string; line: number }[];
}

/** GET /claims/context: what a new claim on a range defaults to. */
export interface ClaimContext {
    file_id: string;
    path: string;
    kind: ClaimKind;
    cite_keys: string[];
    /** Where the keys came from: cites inside the selection, in the sentence around it, or none. */
    source: "selection" | "sentence" | null;
    sentence: string;
    sentence_start: number;
    sentence_end: number;
    line: number;
}

/** Range in a file plus its Yjs sticky form, as sent when creating a thread/claim/suggestion. */
export interface RangeBody {
    file_id: string;
    start: number;
    end: number;
    rel_start?: string;
    rel_end?: string;
}
