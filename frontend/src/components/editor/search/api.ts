/**
 * Client of the project search / replace routes (`GET …/search`, `POST …/replace`), see
 * backend `projects/search.py`. Offsets are UTF-16 code units (JS string / Monaco model offsets), lines 1-based.
 */
import { writingRequest, type ShareAuth } from "@/lib/writing/http";

export interface SearchOptions {
    q: string;
    regex: boolean;
    case: boolean;
    word: boolean;
    include: string;
    exclude: string;
}

export interface SearchMatch {
    from: number;
    to: number;
    line: number;
    before: string;
    /** The text before was cut to fit the preview. */
    cut_before: boolean;
    match: string;
    after: string;
}

export interface FileResult {
    file_id: string;
    path: string;
    generated: string | null;
    /** All matches in the file (`matches` may stop earlier at the cap). */
    count: number;
    matches: SearchMatch[];
}

export interface SearchResult {
    files: FileResult[];
    total: number;
    listed: number;
    file_count: number;
    truncated: boolean;
}

export interface ReplaceRequest extends SearchOptions {
    replacement: string;
    files?: string[];
    expected_counts?: Record<string, number>;
    match_from?: number;
}

export interface ReplaceResult {
    files: { file_id: string; path: string; count: number }[];
    total: number;
    skipped: string[];
}

export function searchApi(projectId: string, auth: ShareAuth | null) {
    const base = `/projects/${encodeURIComponent(projectId)}`;
    return {
        search: (o: SearchOptions, signal?: AbortSignal) =>
            writingRequest<SearchResult>(`${base}/search`, {
                query: { q: o.q, regex: o.regex, case: o.case, word: o.word, include: o.include, exclude: o.exclude },
                signal,
            }, auth),
        replace: (body: ReplaceRequest) => writingRequest<ReplaceResult>(`${base}/replace`, { body }, auth),
    };
}
