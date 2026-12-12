/**
 * Server-sent events over `fetch` (backend `chat/engine.py`). Owner: chat.
 *
 * The turn is a POST with a JSON body, which `EventSource` cannot send, so the
 * stream is read by hand: a `ReadableStream`, decoded as UTF-8, with a carry
 * buffer — a network chunk can end in the middle of an event, or in the middle
 * of a multi-byte character — split on the blank line that ends an event.
 * Each event is `data: <json>`; `data: [DONE]` ends the stream.
 */
import { ApiError, request } from "@/lib/api";

/** A 401 on the stream: probe `/auth/me` the normal way, which runs the app's redirect to /login. */
function notifyUnauthorized(): void {
    void request("/auth/me").catch(() => undefined);
}
import type { ChatEvent as SseEvent } from "@/lib/chatTypes";

/** The sentinel the backend sends last. */
export const SSE_DONE = "[DONE]";

/**
 * The `data:` payload of one raw event block (lines joined with `\n`, as the
 * SSE spec does for multi-line data). `null` for a block without data — a
 * comment (`: keep-alive`) or a bare `event:`/`id:` line.
 */
export function eventData(block: string): string | null {
    const lines: string[] = [];
    for (const raw of block.split("\n")) {
        const line = raw.endsWith("\r") ? raw.slice(0, -1) : raw;
        if (!line.startsWith("data:")) continue;
        let value = line.slice(5);
        if (value.startsWith(" ")) value = value.slice(1);
        lines.push(value);
    }
    return lines.length ? lines.join("\n") : null;
}

/**
 * Incremental parser: feed it decoded text in arbitrary pieces; it returns
 * the `data` payloads of every event completed so far and keeps the rest.
 */
export class SseParser {
    private buffer = "";
    private pendingCr = "";

    /** Payloads of the events completed by `chunk`. */
    push(chunk: string): string[] {
        // Normalise CRLF and bare CR (both legal SSE line ends) so the
        // blank-line split below sees one convention. A CR at the very end may
        // be the first half of a CRLF split across reads: it waits for the next
        // chunk (or `flush`), else "\r" + "\n" would count as two line ends.
        let text = this.pendingCr + chunk;
        this.pendingCr = "";
        if (text.endsWith("\r")) {
            this.pendingCr = "\r";
            text = text.slice(0, -1);
        }
        this.buffer += text.replace(/\r\n?/g, "\n");
        const out: string[] = [];
        let cut: number;
        while ((cut = this.buffer.indexOf("\n\n")) >= 0) {
            const block = this.buffer.slice(0, cut);
            this.buffer = this.buffer.slice(cut + 2);
            const data = eventData(block);
            if (data !== null) out.push(data);
        }
        return out;
    }

    /** Whatever is left when the stream closes (an event without its blank line). */
    flush(): string[] {
        const rest = this.buffer;
        this.buffer = "";
        this.pendingCr = "";
        const data = rest.trim() ? eventData(rest) : null;
        return data !== null ? [data] : [];
    }
}

/** Parses one payload; `null` for `[DONE]` or something that is not JSON. */
export function parseEvent(data: string): SseEvent | "done" | null {
    if (data.trim() === SSE_DONE) return "done";
    try {
        const value: unknown = JSON.parse(data);
        if (value && typeof value === "object" && "type" in value) return value as SseEvent;
    } catch {
        // A malformed line must not take the turn down; it is skipped.
    }
    return null;
}

/**
 * POST `body` to `url` and call `onEvent` for every event until `[DONE]`, the
 * end of the stream, or `signal` aborting. Resolves `true` when `[DONE]` was
 * seen, `false` when the stream just ended. Throws {@link ApiError} for a
 * non-2xx response, and the `AbortError` when aborted.
 */
export async function streamSse(
    url: string,
    body: unknown,
    onEvent: (event: SseEvent) => void,
    signal?: AbortSignal,
): Promise<boolean> {
    const res = await fetch(url, {
        method: "POST",
        headers: { "Content-Type": "application/json", Accept: "text/event-stream" },
        body: JSON.stringify(body),
        credentials: "include",
        signal,
    });
    if (!res.ok) {
        if (res.status === 401) notifyUnauthorized();
        let detail = res.statusText || `HTTP ${res.status}`;
        try {
            const data = (await res.json()) as { detail?: unknown };
            if (typeof data?.detail === "string") detail = data.detail;
        } catch {
            // not JSON — keep the status text
        }
        throw new ApiError(res.status, detail);
    }
    if (!res.body) throw new ApiError(res.status, "empty response");

    const reader = res.body.getReader();
    const decoder = new TextDecoder();
    const parser = new SseParser();

    const handle = (payloads: string[]): boolean => {
        for (const data of payloads) {
            const ev = parseEvent(data);
            if (ev === "done") return true;
            if (ev) onEvent(ev);
        }
        return false;
    };

    try {
        for (;;) {
            const { value, done } = await reader.read();
            // An aborted turn must not deliver one more chunk into a chat
            // that has moved on (a read can settle just before the abort).
            if (signal?.aborted) throw new DOMException("The turn was aborted.", "AbortError");
            if (done) break;
            if (handle(parser.push(decoder.decode(value, { stream: true })))) {
                await reader.cancel().catch(() => undefined);
                return true;
            }
        }
        return handle(parser.push(decoder.decode())) || handle(parser.flush());
    } finally {
        try {
            reader.releaseLock();
        } catch {
            // already released / a read still settling after an abort
        }
    }
}
