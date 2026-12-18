/**
 * Typed fetch wrappers for the REST routes of docs/CONTRACTS.md.
 *
 * Auth is a session cookie (same origin; `credentials: "include"`). A 401 sends
 * the user to the login page via {@link onUnauthorized}. Every non-2xx response
 * throws {@link ApiError} with the HTTP status and the server's `detail`.
 * Everything paper-related is project-scoped: `lib/relatedApi.ts`.
 */
import { i18n } from "@/i18n";
import { BASE_PATH } from "@/lib/basePath";
import type { ApiToken, AuditRow, CreatedToken, IngestReport, Item, Structure, TokenScope, User } from "@/types";

/** The backend's REST root, under the app's path prefix (lib/basePath.ts). */
export const API_BASE = `${BASE_PATH}/api`;

export class ApiError extends Error {
    readonly status: number;
    readonly detail: string;
    readonly code?: string;
    /** Seconds from the `Retry-After` header of a 429, if any. */
    readonly retryAfter?: number;

    constructor(status: number, detail: string, code?: string, retryAfter?: number) {
        super(detail || `HTTP ${status}`);
        this.name = "ApiError";
        this.status = status;
        this.detail = detail;
        this.code = code;
        this.retryAfter = retryAfter;
    }
}

let unauthorizedHandler: (() => void) | null = null;
/** Called once per 401 (the router installs a redirect to /login). */
export function onUnauthorized(fn: () => void): void {
    unauthorizedHandler = fn;
}

function detailOf(body: unknown, fallback: string): string {
    if (body && typeof body === "object" && "detail" in body) {
        const detail = (body as { detail: unknown }).detail;
        if (typeof detail === "string") return detail;
        if (Array.isArray(detail)) {
            return detail
                .map((d) => (d && typeof d === "object" && "msg" in d ? String(d.msg) : String(d)))
                .join("; ");
        }
        if (detail != null) return JSON.stringify(detail);
    }
    return fallback;
}

export interface RequestOptions {
    method?: string;
    /** JSON-encoded unless it is FormData or a Blob (sent as it is, e.g. a project archive). */
    body?: unknown;
    /** A list repeats its key (`ids=a&ids=b`). */
    query?: Record<string, string | number | boolean | undefined | null | readonly string[]>;
    signal?: AbortSignal;
    /** Do not redirect to /login on 401 (the auth probe itself). */
    quiet401?: boolean;
    /** Extra request headers (e.g. X-Share-Token for guests of a shared project). */
    headers?: Record<string, string>;
}

export function apiUrl(path: string, query?: RequestOptions["query"]): string {
    let url = `${API_BASE}${path}`;
    if (query) {
        const params = new URLSearchParams();
        for (const [k, v] of Object.entries(query)) {
            if (Array.isArray(v)) v.forEach((x: string) => params.append(k, x));
            else if (v !== undefined && v !== null && v !== "") params.set(k, String(v));
        }
        const qs = params.toString();
        if (qs) url += `?${qs}`;
    }
    return url;
}

export async function request<T>(path: string, opts: RequestOptions = {}): Promise<T> {
    const headers: Record<string, string> = { Accept: "application/json", ...opts.headers };
    let body: BodyInit | undefined;
    if (opts.body instanceof FormData) {
        body = opts.body;
    } else if (opts.body instanceof Blob) {
        headers["Content-Type"] = opts.body.type || "application/octet-stream";
        body = opts.body;
    } else if (opts.body !== undefined) {
        headers["Content-Type"] = "application/json";
        body = JSON.stringify(opts.body);
    }
    let res: Response;
    try {
        res = await fetch(apiUrl(path, opts.query), {
            method: opts.method ?? (body ? "POST" : "GET"),
            headers,
            body,
            credentials: "include",
            signal: opts.signal,
        });
    } catch (err) {
        if (err instanceof DOMException && err.name === "AbortError") throw err;
        throw new ApiError(0, err instanceof Error ? err.message : String(err));
    }
    const text = await res.text();
    let data: unknown = undefined;
    if (text) {
        try {
            data = JSON.parse(text);
        } catch {
            data = text;
        }
    }
    if (!res.ok) {
        if (res.status === 401 && !opts.quiet401) unauthorizedHandler?.();
        const code = data && typeof data === "object" && "code" in data ? String((data as { code: unknown }).code) : undefined;
        const retry = Number(res.headers.get("retry-after")) || undefined;
        throw new ApiError(res.status, detailOf(data, res.statusText || `HTTP ${res.status}`), code, retry);
    }
    return data as T;
}

const enc = encodeURIComponent;

/** Structure entries as the backend sends them (lists carry `caption`/`latex`/`reference`, outline only `page`). */
export interface RawEntry {
    key: string;
    label?: string | null;
    page?: number | null;
    locator?: Item["locator"];
    level?: number;
    caption?: string | null;
    latex?: string | null;
    reference?: { raw?: string; title?: string; authors?: unknown; year?: unknown } | null;
    text?: string | null;
}
export interface RawStructure {
    paper_id: string;
    ref: string;
    state?: string;
    file_id?: string | null;
    outline?: RawEntry[];
    figures?: RawEntry[];
    tables?: RawEntry[];
    equations?: RawEntry[];
    references?: RawEntry[];
    missing_layers?: string[];
    processing?: {
        status?: string; error?: string | null; processed_at?: string | null;
        steps?: { kind?: string; name?: string; status: string }[];
        ingest?: IngestReport | null;
    } | null;
}

function entryText(e: RawEntry): string | null {
    if (e.text) return e.text;
    if (e.caption) return e.caption;
    if (e.latex) return e.latex;
    const r = e.reference;
    if (r) return r.raw ?? [r.title, r.year].filter(Boolean).join(", ") ?? null;
    return null;
}

function toItem(kind: Item["kind"]): (e: RawEntry) => Item & { level?: number } {
    return (e) => ({
        key: e.key,
        kind,
        label: e.label ?? null,
        text: entryText(e),
        locator: e.locator ?? (e.page ? { page: e.page, rects: [] } : null),
        level: e.level,
    });
}

/** Maps the backend's structure payload onto {@link Structure}. */
export function normaliseStructure(raw: RawStructure): Structure {
    const p = raw.processing;
    return {
        paper_id: raw.paper_id,
        ref: raw.ref,
        file_id: raw.file_id ?? null,
        outline: (raw.outline ?? []).map(toItem("section")),
        figures: (raw.figures ?? []).map(toItem("figure")),
        tables: (raw.tables ?? []).map(toItem("table")),
        equations: (raw.equations ?? []).map(toItem("equation")),
        references: (raw.references ?? []).map(toItem("reference")),
        missing_layers: raw.missing_layers ?? [],
        processing: p ? {
            status: p.status ?? raw.state ?? "",
            error: p.error ?? null,
            processed_at: p.processed_at ?? null,
            steps: (p.steps ?? []).map((s) => ({ name: s.name ?? s.kind ?? "", status: s.status })),
            ingest: p.ingest ?? null,
        } : undefined,
    };
}

export interface AuthConfig {
    /** "Sign in with SQA" (Keycloak) is offered. */
    oidc: boolean;
    /** The password form is offered. */
    local: boolean;
    /** The password form is the emergency admin access only (AUTH_MODE=oidc + EMERGENCY_LOCAL_ADMIN). */
    emergency: boolean;
}

/** Full-page navigation target that starts the Keycloak sign-in and returns to `next`. */
export function oidcLoginUrl(next: string): string {
    return apiUrl("/auth/oidc/login", { next });
}

export const api = {
    health: () => request<{ status: string }>("/health"),

    auth: {
        me: () => request<User>("/auth/me", { quiet401: true }),
        login: (username: string, password: string) =>
            request<User>("/auth/login", { body: { username, password }, quiet401: true }),
        /** Which sign-ins the login page offers (AUTH_MODE, docs/develop/auth.md). */
        config: () => request<AuthConfig>("/auth/config", { quiet401: true }),
        /** `logout_url` is set when the provider session should end too (OIDC_LOGOUT). */
        logout: () => request<{ ok: boolean; logout_url?: string | null }>("/auth/logout", { method: "POST" }),
        changePassword: (old_password: string, new_password: string) =>
            request<void>("/auth/password", { body: { old_password, new_password } }),
    },

    users: {
        list: () => request<User[]>("/users"),
        create: (body: { username: string; display_name: string; password: string; role: User["role"] }) =>
            request<User>("/users", { body }),
        update: (id: string, patch: Partial<Pick<User, "display_name" | "role" | "disabled">> & { password?: string }) =>
            request<User>(`/users/${enc(id)}`, { method: "PATCH", body: patch }),
    },

    /** The user's tokens across all projects (read-only overview; tokens are created inside a project). */
    tokens: {
        list: () => request<ApiToken[]>("/tokens"),
        create: (body: { name: string; scopes: TokenScope[]; expires_days?: number | null }) =>
            request<CreatedToken>("/tokens", { body }),
        revoke: (id: string) => request<void>(`/tokens/${enc(id)}`, { method: "DELETE" }),
        calls: (id: string) => request<AuditRow[]>(`/tokens/${enc(id)}/calls`),
    },

    /** Agent tokens of one project (members >= editor create them; a token sees only its project). */
    projectTokens: (projectId: string) => {
        const base = `/projects/${enc(projectId)}/tokens`;
        return {
            list: () => request<ApiToken[]>(base),
            create: (body: { name: string; scopes: TokenScope[]; expires_days?: number | null }) =>
                request<CreatedToken>(base, { body }),
            revoke: (id: string) => request<void>(`${base}/${enc(id)}`, { method: "DELETE" }),
            calls: (id: string) => request<AuditRow[]>(`${base}/${enc(id)}/calls`),
        };
    },
};

export type Api = typeof api;

/** The backend is not there (network failure, or the dev proxy/nginx answering for it). */
export function isUnreachable(status: number | null | undefined): boolean {
    return status === 0 || status === 502 || status === 503 || status === 504;
}

/** 429 codes with their own message (ADR 3 §10, docs/develop/auth.md "Guest quotas"). */
const LIMIT_CODES = new Set(["link_quota_exceeded", "model_rate_limited"]);

export function errorText(err: unknown): string {
    if (err instanceof ApiError && err.code && LIMIT_CODES.has(err.code)) {
        const minutes = Math.max(1, Math.ceil((err.retryAfter ?? 3600) / 60));
        return i18n.global.t(`shell.limits.${err.code}`, { minutes });
    }
    if (err instanceof ApiError) return err.detail || `HTTP ${err.status}`;
    return err instanceof Error ? err.message : String(err);
}
