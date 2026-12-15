/**
 * Client for the project's source routes (`/api/projects/{id}/sources`, people only; agents use the
 * tools). Guests of a share link pass their {@link ShareAuth} and read open sources only.
 */
import { ApiError, apiUrl, request } from "@/lib/api";
import { shareHeaders, shareQuery, writingRequest, type ShareAuth } from "@/lib/writing/http";
import type { ArtefactDocument } from "./artefact";
import type { SourceBrief, SourceContent, SourceDetail } from "./types";

const enc = encodeURIComponent;

/** What a write answers: the source after it, and whether the bytes made a new version. */
export type SourceWritten = SourceBrief & { new_version?: boolean };

export function sourcesApi(projectId: string, auth: ShareAuth | null = null) {
    const base = `/projects/${enc(projectId)}/sources`;
    const req = <T>(path: string, opts = {}) => writingRequest<T>(`${base}${path}`, opts, auth);
    const one = (source: string) => `/${enc(source)}`;
    return {
        list: () => req<SourceBrief[]>(""),
        get: (source: string) => req<SourceDetail>(one(source)),
        /** The text of a version (default: the head) or of the span `selector` names; data sources answer
         *  the window `page` (rows, JSON children or lines; limit 1..5000) with its structure in `data`. */
        content: (source: string, version?: string | null, selector?: string | null, page?: { offset?: number; limit?: number }) =>
            req<SourceContent>(`${one(source)}/content`, {
                query: { version: version || undefined, selector: selector || undefined, offset: page?.offset || undefined, limit: page?.limit },
            }),
        /** An HTML artefact for the sandboxed frame: `srcdoc` behind the no-network policy, its elements. */
        document: (source: string, version?: string | null) =>
            req<ArtefactDocument>(`${one(source)}/document`, { query: { version: version || undefined } }),
        /** The exact bytes of a version as text (notes are edited from these, not from the normalised lines). */
        raw: async (source: string, version: string): Promise<string> => {
            const res = await fetch(apiUrl(`${base}${one(source)}/versions/${enc(version)}/raw`), {
                credentials: "include", headers: shareHeaders(auth),
            });
            if (!res.ok) throw new ApiError(res.status, res.statusText || `HTTP ${res.status}`);
            return res.text();
        },
        /** Where the raw bytes download from (an attachment, never rendered). */
        rawUrl: (source: string, version: string) => {
            const url = apiUrl(`${base}${one(source)}/versions/${enc(version)}/raw`);
            const share = shareQuery(auth);
            return share ? `${url}?${share}` : url;
        },
        /** An image version's pixels for `<img>`: the bytes as uploaded, or (`selector`, `maxSide`) a PNG
         *  crop or scale; a named version is cached as immutable. */
        imageUrl: (source: string, version: string, opts: { selector?: string | null; maxSide?: number | null } = {}) => {
            const query = new URLSearchParams({ version });
            if (opts.selector) query.set("selector", opts.selector);
            if (opts.maxSide) query.set("max_side", String(Math.round(opts.maxSide)));
            const share = shareQuery(auth);
            return `${apiUrl(`${base}${one(source)}/image`)}?${query}${share ? `&${share}` : ""}`;
        },
        /** The columns that identify a CSV/TSV source's rows across versions (null: by content). */
        setRowKey: (source: string, rowKey: string[] | null) =>
            req<SourceBrief>(`${one(source)}/settings`, { method: "PUT", body: { row_key: rowKey } }),
        /** A new source from a file, or (with `key`) a new version of the uploaded source `key`. */
        upload: (file: File, key?: string) => {
            const form = new FormData();
            form.append("file", file);
            if (key) form.append("key", key);
            return req<SourceWritten>("/upload", { body: form });
        },
        /** Cite a project file (created once, snapshotted now). */
        addProjectFile: (path: string) => req<SourceBrief>("", { body: { project_file: path } }),
        /** A web link (only once the server resolves `web`; the worker fetches it). */
        addLink: (url: string) => req<SourceBrief & { existing: boolean }>("/links", { body: { url } }),
        /** Fetch a web link again (queued for the worker; the brief's `fetch` shows its state). */
        refetch: (source: string) => req<SourceBrief>(`${one(source)}/refetch`, { body: {} }),
        createNote: (text: string, name?: string) => req<SourceWritten>("/notes", { body: { text, name } }),
        /** A new version of a note (identical text makes none). */
        saveNote: (source: string, text: string, name?: string) =>
            req<SourceWritten>(`${one(source)}/note`, { method: "PUT", body: { text, name } }),
        /** Un-flagging needs `confirm` (after `confirmUnflag`; ADR 3 §3). */
        setConfidential: (source: string, confidential: boolean, confirm = false) =>
            req<SourceBrief>(one(source), { method: "PATCH", body: { confidential, confirm } }),
        remove: (source: string) =>
            req<{ key: string; removed: boolean; claims_changed: string[] }>(one(source), { method: "DELETE" }),
    };
}

export type SourcesApi = ReturnType<typeof sourcesApi>;

/** The kinds this server resolves (people only; guests add nothing). */
export function sourceKinds(): Promise<string[]> {
    return request<{ kinds: string[] }>("/source-kinds", { quiet401: true }).then((r) => r.kinds);
}
