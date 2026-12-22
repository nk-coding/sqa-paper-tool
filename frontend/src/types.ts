/** Shapes of the REST API. */

/** A citation marker in a sentence (ADR 12 §1): where it stands in the text and the reference it names. */
export interface CitationMarker {
    start: number;
    end: number;
    marker: string;
    ref_key: string;
}

export type Role = "admin" | "member";
export type PaperState = "registered" | "pdf_uploaded" | "processing" | "ready" | "failed";
export type TokenScope = "read" | "register" | "verify" | "projects:read" | "projects:write" | "git";

export interface User {
    id: string;
    username: string;
    display_name: string;
    role: Role;
    disabled?: boolean;
    created_at?: string;
    /** local = password account; oidc = signs in with SQA (Keycloak), has no password. */
    auth_source?: "local" | "oidc";
    email?: string | null;
}

export interface Author {
    name: string;
    orcid?: string | null;
}

export interface Paper {
    id: string;
    ref: string;
    title: string | null;
    authors: Author[];
    year: number | null;
    venue: string | null;
    abstract?: string | null;
    doi: string | null;
    arxiv_id: string | null;
    state: PaperState;
    current_file_id: string | null;
    created_at: string;
    updated_at?: string;
    page_count?: number | null;
}

export interface Page<T> {
    items: T[];
    total: number;
}

/** Item locator: 1-based page, rects in PDF points with top-left origin. */
export interface Locator {
    page: number;
    rects: number[][];
}

export type ItemKind =
    | "page" | "section" | "paragraph" | "sentence" | "figure" | "table" | "equation" | "reference" | "caption";

export interface Item {
    key: string;
    kind: ItemKind;
    label: string | null;
    text: string | null;
    locator: Locator | null;
    data?: Record<string, unknown> | null;
    section_key?: string | null;
}

/** One block of a paper read as text (`GET …/papers/{id}/text`, the phone reader's Text view, ADR 7 §3). */
export type TextBlock =
    | { kind: "section"; key: string; label: string | null; text: string; level: number; page: number | null }
    | { kind: "paragraph"; key: string | null; page: number | null; sentences: { key: string; text: string; citations?: CitationMarker[] }[] }
    | { kind: "figure" | "table"; key: string; label: string | null; caption: string; page: number | null }
    | { kind: "equation"; key: string; label: string | null; text: string; page: number | null };

export interface OutlineEntry extends Item {
    level?: number;
}

export interface Structure {
    paper_id: string;
    ref: string;
    file_id: string | null;
    outline: OutlineEntry[];
    figures: Item[];
    tables: Item[];
    equations: Item[];
    references: Item[];
    /** Layers the analysis lacks because GROBID did not run (backend `ingest/gaps.py`); [] when complete. */
    missing_layers: string[];
    processing?: {
        status: string;
        error?: string | null;
        processed_at?: string | null;
        steps?: { name: string; status: string }[];
        ingest?: IngestReport | null;
    };
}

/** `papers.metadata.ingest` of the current file (backend `ingest/handlers.py`). */
export interface IngestReport {
    sources?: string[];
    warnings?: string[];
    /** Present when embeddings are on: passages with a vector out of all (`failed` = chunk positions). */
    embedding?: { embedded: number; total: number; failed?: number[] };
}

/** Where a project paper came from (`project_papers.source`). */
export type PaperSource = "upload" | "reuse" | "search" | "bibtex" | "agent" | "migrated";

/** A paper as a project holds it: the shared paper plus the project's own note, key and flag. */
export interface ProjectPaper extends Paper {
    /** BibTeX key of the managed `sqa-refs.bib` (stable per project). */
    key: string | null;
    note: string;
    /** Never offered for reuse, invisible to agent tokens and share-link guests. */
    confidential: boolean;
    /** In a copy: confidential in the original, so it stays confidential here (ADR 3 §7). */
    confidential_locked?: boolean;
    source: PaperSource | null;
    added_at: string | null;
    /** Claims of the manuscript citing it. */
    claim_count: number;
    /** Layers a ready paper's analysis lacks because GROBID did not run (backend `ingest/gaps.py`). */
    missing_layers?: string[];
}

/** The project's view of a paper's state: `missing` = no ready PDF yet (the former "wanted"). */
export type RelatedState = "ready" | "processing" | "missing" | "failed";

/** `POST …/papers/lookup`: is the paper already in the house? Never says where. */
export interface PaperLookup {
    exists: boolean;
    /** This project holds it already. */
    in_project?: boolean;
    paper: Pick<Paper, "title" | "authors" | "year" | "doi" | "arxiv_id" | "state"> | null;
}

/** `POST …/papers` and `…/papers/upload`: the project paper and whether an existing one was linked. */
export interface AddedPaper {
    paper: ProjectPaper;
    reused: boolean;
    /** The project held it before. */
    already?: boolean;
}

/** One hit of the hybrid search over a project's related work. */
export interface RelatedHit {
    paper_id: string;
    ref: string;
    title: string | null;
    key: string;
    kind: ItemKind | null;
    label: string | null;
    text: string;
    locator: Locator | null;
    score?: number | null;
}

export type BibtexMatch = "existing" | "new" | "ambiguous";

export interface BibtexPreviewRow {
    key: string;
    title: string | null;
    identifier: string | null;
    match: BibtexMatch;
    /** Not a paper (a website, software, whole proceedings): left out unless ticked. */
    other?: boolean;
    paper_id?: string | null;
    has_pdf: boolean;
}

/** What a .bib's reader could not take as written: the entry is missing or lost a value. */
export interface BibtexProblem {
    code: "duplicate_field" | "duplicate_key" | "unreadable";
    key: string | null;
    line: number;
    detail: string;
}

export interface BibtexPreview {
    rows: BibtexPreviewRow[];
    problems: BibtexProblem[];
}

/** *Move to Literature* of a .bib file; `asks`: sqa-refs has to be added where the file is loaded. */
export interface BibMovePlan extends BibtexPreview {
    path: string;
    loads: { path: string; line: number; command: string; managed: boolean }[];
    asks: boolean;
}

export interface BibMoveResult {
    added: number;
    created: number;
    /** Keys taken out of the .bib. */
    moved: string[];
    /** Entries that stayed, and why (`collections.move.kept.*`). */
    kept: { key: string; reason: string }[];
    /** The .bib was left as it is. */
    copied_only: boolean;
    /** Files that were edited. */
    changed: string[];
    emptied: boolean;
    problems: BibtexProblem[];
}

export interface ApiToken {
    id: string;
    name: string;
    prefix: string;
    scopes: TokenScope[];
    created_at: string;
    expires_at: string | null;
    last_used_at: string | null;
    revoked_at: string | null;
    /** The project the token sees (null only for revoked legacy user-wide tokens). */
    project_id?: string | null;
    project_title?: string | null;
}

export interface CreatedToken {
    token: ApiToken;
    secret: string;
}

export interface AuditRow {
    id: number;
    at: string;
    tool: string;
    paper_id: string | null;
    paper_ref?: string | null;
    item_key: string | null;
    chars_returned: number;
    status: string;
    /** Free-form call details; the backend puts the paper's `paper_ref` here. */
    detail?: { paper_ref?: string | null; [k: string]: unknown } | null;
}

/** Document key in chat/citation contexts: the paper id (the chat arrives in M4). */
export type DocKind = string;

export interface ContextItem {
    kind: DocKind;
    page_from: number;
    page_to: number;
    text?: string;
}

/** A citation source of an agent answer (registry entry, thesis-platform shape; M4 adds item keys). */
export interface Source {
    no: number;
    kind: DocKind;
    page: number;
    quote: string;
    matches: string[];
}
