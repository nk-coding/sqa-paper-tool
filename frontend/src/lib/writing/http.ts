/**
 * Request helper for writing-project routes (shared by lib/writing and lib/annotations).
 * Guests of a shared project (/s/:token) authenticate with X-Share-Token instead of the
 * session cookie; their display name travels as X-Guest-Name.
 */
import { request, type RequestOptions } from "@/lib/api";

export interface ShareAuth {
    shareToken: string | null;
    guestName?: string | null;
}

export function shareHeaders(auth?: ShareAuth | null): Record<string, string> {
    if (!auth?.shareToken) return {};
    const h: Record<string, string> = { "X-Share-Token": auth.shareToken };
    if (auth.guestName) h["X-Guest-Name"] = encodeURIComponent(auth.guestName);
    return h;
}

export function writingRequest<T>(path: string, opts: RequestOptions = {}, auth?: ShareAuth | null): Promise<T> {
    return request<T>(path, { ...opts, quiet401: opts.quiet401 ?? !!auth?.shareToken, headers: { ...opts.headers, ...shareHeaders(auth) } });
}

/** Query-string form for URLs the browser loads directly (PDF, downloads, EventSource). */
export function shareQuery(auth?: ShareAuth | null): string {
    return auth?.shareToken ? `share=${encodeURIComponent(auth.shareToken)}` : "";
}
