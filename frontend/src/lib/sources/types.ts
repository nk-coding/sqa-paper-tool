import type { SourceData, SourceSettings, VisionDescription } from "./viewTypes";

/**
 * Project sources (ADR 2; backend `sqa_papers/sources/service.py`): code, notes and, as their streams
 * land, data, web links, images and HTML artefacts. Every version is immutable; evidence cites a span of
 * one version as `src:<key>@<version>#<selector>`.
 */
import type { WebLayer } from "./web";

/** Kinds the ADR names; a server may resolve fewer (`GET /api/source-kinds`). */
export type SourceKind = "code" | "note" | "data" | "web" | "image" | "html" | (string & {});
export type SourceOrigin = "upload" | "project_file" | "note" | "url" | "artefact" | (string & {});

export interface SourceHead {
    id: string;
    /** First 12 hex digits of the version's sha256. */
    version: string;
    seq: number;
    size: number;
    created_at: string;
}

export interface SourceCitations {
    current: number;
    lost: number;
    claims: number;
    /** Evidence whose cited span a newer version changed (kept with `prev_version` for the diff). */
    changed?: number;
}

/** The list shape of a source. */
export interface SourceBrief {
    id: string;
    key: string;
    kind: SourceKind;
    /** Code: the language (`python`), notes `markdown`. */
    format: string;
    /** Short, the extension last (it decides the highlighting). */
    name: string;
    /** Where it is from (repository, folder), shown behind the name in brackets; "" when nothing was said. */
    detail?: string;
    origin: SourceOrigin;
    path: string | null;
    url: string | null;
    confidential: boolean;
    /** A project file stays open (it is in the tree, git and zips anyway). */
    confidential_locked: boolean;
    head: SourceHead | null;
    address: string;
    citations: SourceCitations;
    /** Kind settings (CSV/TSV: `row_key`). */
    settings?: SourceSettings;
    /** A web link's fetch (null for every other kind); poll the source while queued or fetching. */
    fetch: SourceFetch | null;
    created_via: string;
    created_at: string;
    updated_at: string;
}

export interface SourceFetch {
    state: "queued" | "fetching" | "done" | "failed";
    job_id: number | null;
    requested_at: string | null;
    requested_via: "user" | "token" | null;
    started_at: string | null;
    finished_at: string | null;
    error: string | null;
    code: "refused" | "pdf" | "unsupported" | "too_large" | "timeout" | "http" | "failed" | "disabled" | null;
    new_version: boolean | null;
    version: string | null;
    seq: number | null;
}

export interface SourceVersion {
    id: string;
    version: string;
    seq: number;
    size: number;
    mime: string;
    meta: Record<string, unknown>;
    created_at: string;
    created_via: string;
    head: boolean;
}

/** Evidence citing the source (detail view). */
export interface SourceCitation {
    claim_id: string;
    address: string;
    selector: string;
    state: "current" | "lost";
    version: string;
    prev_version: string | null;
    prev_selector: string | null;
    added_via: string;
    added_at: string;
}

export interface SourceDetail extends SourceBrief {
    versions: SourceVersion[];
    evidence: SourceCitation[];
}

/** Where a span sits (`locator` in the API). */
export type SourceLocator =
    | { kind: "lines"; start: number; end: number }
    | { kind: "passage"; unit: string; start: number; end: number; lines?: [number, number] }
    | { kind: "whole" }
    | { kind: string; [k: string]: unknown };

/** `GET …/sources/{source}/content`: a version's text, or the span a selector names. */
export interface SourceContent {
    source: SourceBrief;
    version: string;
    seq: number;
    head: boolean;
    address: string;
    selector: string;
    label: string;
    locator: SourceLocator;
    text: string;
    meta: Record<string, unknown>;
    mime: string;
    truncated: boolean;
    /** Data sources: the window's structure (rows, a JSON node's children, lines). */
    data?: SourceData;
    /** Images: what vision models said about the region (model output, beside the source). */
    vision?: VisionDescription[];
    /** Web sources, read without a selector: the whole extracted text layer (the web viewer's data). */
    layer?: WebLayer;
}
