/**
 * Project events (GET /api/projects/{id}/events, SSE with `event: <type>`) over one
 * EventSource. Named SSE events need a listener per type, so a type is subscribed on
 * the source the first time somebody asks for it. EventSource reconnects by itself.
 */
import type { ProjectEvent } from "./types";

type Listener = (e: ProjectEvent) => void;

/** A push whose changes collided with live edits (event `git` with `warning: "conflicts"`). */
export interface GitConflict {
    paths: string[];
    head: string | null;
}

/** The conflict a `git` event reports, or null for every other `git` event. */
export function gitConflictOf(data: Record<string, unknown>): GitConflict | null {
    if (data.warning !== "conflicts") return null;
    const paths = Array.isArray(data.paths) ? data.paths.filter((p): p is string => typeof p === "string") : [];
    return { paths, head: typeof data.head === "string" ? data.head : null };
}

export const KNOWN_EVENTS = ["files", "build", "positions", "comments", "claims", "groups", "suggestions", "refs", "git", "members", "project", "presence", "papers"];

function parseData(raw: string): Record<string, unknown> {
    try {
        const v = JSON.parse(raw) as unknown;
        return v && typeof v === "object" ? (v as Record<string, unknown>) : { value: v };
    } catch {
        return { value: raw };
    }
}

export class ProjectEvents {
    private source: EventSource | null = null;
    private readonly listeners = new Map<string, Set<Listener>>();
    private readonly attached = new Set<string>();

    private readonly url: string;

    constructor(url: string) {
        this.url = url;
    }

    start(): void {
        if (this.source || typeof EventSource === "undefined") return;
        this.source = new EventSource(this.url, { withCredentials: true });
        for (const type of new Set([...KNOWN_EVENTS, ...this.listeners.keys()])) this.attach(type);
    }

    stop(): void {
        this.source?.close();
        this.source = null;
        this.attached.clear();
    }

    /** Subscribe to one event type ("*" = every type); returns the unsubscribe function. */
    on(type: string, fn: Listener): () => void {
        let set = this.listeners.get(type);
        if (!set) this.listeners.set(type, (set = new Set()));
        set.add(fn);
        if (type !== "*") this.attach(type);
        return () => set.delete(fn);
    }

    /** Deliver an event to its subscribers (also used for local, optimistic events). */
    emit(event: ProjectEvent): void {
        for (const fn of this.listeners.get(event.type) ?? []) fn(event);
        for (const fn of this.listeners.get("*") ?? []) fn(event);
    }

    private attach(type: string): void {
        if (!this.source || this.attached.has(type)) return;
        this.attached.add(type);
        this.source.addEventListener(type, (e) => this.emit({ type, data: parseData((e as MessageEvent<string>).data) }));
    }
}
