/**
 * The manuscript PDF in a window of its own (docs/develop/pdf-window.md): the protocol between a
 * project's editor tabs and its detached PDF window, over one BroadcastChannel per project. Same
 * origin only, so every message comes from this app; nothing here leaves the browser.
 *
 * Both sides say hello on start and then every {@link HEARTBEAT_MS}; a page says goodbye on
 * `pagehide`, and one not heard from for {@link aliveFor} counts as gone (a crash, a killed tab).
 * An editor tab gives the PDF pane's space back to the editor while a window is open
 * ({@link WindowsSeen}). The window sends double-clicks and selection drafts to one editor tab: the
 * one focused last that serves them (its PDF pane is mounted; {@link EditorsSeen}), and shows that
 * tab's mark. Several editor tabs of a project therefore never answer the same request twice.
 */
import type { PdfMark } from "@/components/pdf/mark";
import type { PagePoint, PdfSelection } from "@/components/pdf/selection";
import type { DraftKind } from "@/lib/annotations/store";

export const HEARTBEAT_MS = 2000;
/** A visible page not heard from for this long is gone. */
export const ALIVE_MS = 7000;
/** A hidden page's timers are throttled (Chrome: once a minute after five minutes hidden). */
export const ALIVE_HIDDEN_MS = 75_000;
/** A window just opened has this long to say hello before the PDF pane comes back. */
export const OPENING_MS = 15_000;
/** A window that said goodbye still counts this long: a reload says hello again within it. */
export const GOODBYE_GRACE_MS = 1500;

export function channelName(projectId: string): string {
    return `pdf-window:${projectId}`;
}

/** The window's name for `window.open`: one window per project, opening it again reuses it. */
export function windowName(projectId: string): string {
    return `pdf-window-${projectId}`;
}

/** How long a peer counts as there after its last word. */
export function aliveFor(hidden: boolean): number {
    return hidden ? ALIVE_HIDDEN_MS : ALIVE_MS;
}

/** What an editor tab says about itself in every hello. */
export interface EditorHello {
    id: string;
    /** When the tab was last focused (ms epoch; 0: never): the window talks to the latest. */
    focusedAt: number;
    hidden: boolean;
    /** Its PDF pane is mounted and answers double-clicks and drafts. */
    serving: boolean;
    /** The compile target it shows (the window shows the same document). */
    target: string | null;
    /** The drafts its role allows from a PDF selection. */
    kinds: DraftKind[];
}

/** A forward search without a word-matched mark: SyncTeX's box on its page. */
export interface PdfReveal {
    page: number;
    rects: number[][];
}

export type PdfWindowMessage =
    // editor tab → window
    | { type: "editor"; editor: EditorHello }
    | { type: "editor-gone"; id: string }
    | { type: "mark"; from: string; build: number | null; mark: PdfMark | null }
    | { type: "reveal"; from: string; reveal: PdfReveal }
    | { type: "notice"; key: string }
    /** "Show the PDF here again": every window closes, every editor tab takes the PDF back. */
    | { type: "close" }
    // window → editor tabs; `page`: where its reader is, for the pane that takes the PDF back
    | { type: "window"; id: string; hidden: boolean; page: number | null }
    /** `now`: no reload grace (the window asked to be shown in the editor again). */
    | { type: "window-gone"; id: string; page: number | null; now: boolean }
    | { type: "inverse"; to: string; point: PagePoint; before: string; after: string }
    | { type: "draft"; to: string; kind: DraftKind; selection: PdfSelection };

const TYPES = new Set<string>(["editor", "editor-gone", "mark", "reveal", "notice", "close", "window", "window-gone", "inverse", "draft"]);

export function isPdfWindowMessage(data: unknown): data is PdfWindowMessage {
    return !!data && typeof data === "object" && TYPES.has((data as { type?: unknown }).type as string);
}

/** Pages heard from, each until its deadline; a dismissed one is not taken back by a late hello. */
export class Peers<T> {
    private readonly until = new Map<string, { info: T; until: number }>();
    private readonly dismissed = new Set<string>();

    /** A hello; true when the peer is new (it gets an answer at once). */
    heard(id: string, info: T, hidden: boolean, now: number): boolean {
        if (this.dismissed.has(id)) return false;
        const known = this.until.has(id) && this.until.get(id)!.until > now;
        this.until.set(id, { info, until: now + aliveFor(hidden) });
        return !known;
    }

    /** A goodbye: gone after `grace`. */
    left(id: string, now: number, grace = 0): void {
        const p = this.until.get(id);
        if (p) p.until = Math.min(p.until, now + grace);
    }

    /** Gone for good, whatever it says later. */
    dismiss(id: string): void {
        this.dismissed.add(id);
        this.until.delete(id);
    }

    alive(now: number): T[] {
        const out: T[] = [];
        for (const [id, p] of this.until) {
            if (p.until > now) out.push(p.info);
            else this.until.delete(id);
        }
        return out;
    }

    ids(now: number): string[] {
        this.alive(now);
        return [...this.until.keys()];
    }
}

/** An editor tab's view of the project's PDF windows. */
export class WindowsSeen {
    private readonly windows = new Peers<string>();
    private openingUntil = 0;
    /** Where the reader of a window was last heard to be (consumed by the pane that takes the PDF back). */
    lastPage: number | null = null;

    /** A window was just opened from here: the pane gives way before it says hello. */
    opening(now: number): void {
        this.openingUntil = now + OPENING_MS;
    }

    /** A message on the channel; true when a window is new (it should hear our hello and mark). */
    receive(msg: PdfWindowMessage, now: number): boolean {
        if (msg.type === "window" || msg.type === "window-gone") this.lastPage = msg.page ?? this.lastPage;
        if (msg.type === "window") {
            this.openingUntil = 0;
            return this.windows.heard(msg.id, msg.id, msg.hidden, now);
        }
        if (msg.type === "window-gone") {
            if (msg.now) this.windows.dismiss(msg.id);
            else this.windows.left(msg.id, now, GOODBYE_GRACE_MS);
        }
        if (msg.type === "close") this.dismissAll(now);
        return false;
    }

    /** "Show the PDF here again": every window known now is gone, even if it keeps talking. */
    dismissAll(now: number): void {
        for (const id of this.windows.ids(now)) this.windows.dismiss(id);
        this.openingUntil = 0;
    }

    /** A PDF window is open (or being opened) for the project. */
    open(now: number): boolean {
        return this.openingUntil > now || this.windows.alive(now).length > 0;
    }
}

/** The PDF window's view of the project's editor tabs, and the mark each of them sent last. */
export class EditorsSeen {
    private readonly editors = new Peers<EditorHello>();
    private readonly marks = new Map<string, { build: number | null; mark: PdfMark | null }>();

    /** A message on the channel; true when an editor tab is new (it should hear our hello). */
    receive(msg: PdfWindowMessage, now: number): boolean {
        switch (msg.type) {
            case "editor":
                return this.editors.heard(msg.editor.id, msg.editor, msg.editor.hidden, now);
            case "editor-gone":
                this.editors.dismiss(msg.id);
                this.marks.delete(msg.id);
                return false;
            case "mark":
                this.marks.set(msg.from, { build: msg.build, mark: msg.mark });
                return false;
            default:
                return false;
        }
    }

    /** The editor tab the window talks to: of those that serve, the one focused last. */
    active(now: number): EditorHello | null {
        let best: EditorHello | null = null;
        for (const e of this.editors.alive(now)) if (e.serving && (!best || e.focusedAt > best.focusedAt)) best = e;
        return best;
    }

    /** The active tab's mark, when it was found in the build the window shows. */
    markFor(now: number, build: number | null): PdfMark | null {
        const id = this.active(now)?.id;
        const m = id ? this.marks.get(id) : undefined;
        return m && m.build === build ? m.mark : null;
    }
}

/** The channel as both sides use it: typed, and every message posted as plain data. */
export interface PdfChannel {
    post(msg: PdfWindowMessage): void;
    listen(fn: (msg: PdfWindowMessage) => void): void;
    close(): void;
}

/** The project's channel, or null where the browser has none (no window then). */
export function openPdfChannel(projectId: string, make = (name: string) => new BroadcastChannel(name)): PdfChannel | null {
    if (typeof BroadcastChannel === "undefined") return null;
    const ch = make(channelName(projectId));
    return {
        // Plain data: marks and selections may come out of Vue state (proxies do not clone).
        post: (msg) => ch.postMessage(JSON.parse(JSON.stringify(msg))),
        listen: (fn) => ch.addEventListener("message", (e: MessageEvent) => isPdfWindowMessage(e.data) && fn(e.data)),
        close: () => ch.close(),
    };
}

/** What a page does over its life on the channel. */
export interface PageCalls {
    hello(): void;
    goodbye(): void;
    /** Every heartbeat, after the hello (also while leaving: bookkeeping only). */
    beat(): void;
}

/**
 * A page's life on the channel: hello on every heartbeat and visibility change, goodbye on `pagehide`,
 * and silence after the goodbye. A closing page fires `visibilitychange` (hidden) after `pagehide`;
 * a hello then would count the page as a hidden one for {@link ALIVE_HIDDEN_MS}, so the editor would
 * take the PDF back only after a minute. A page restored from the back/forward cache speaks again.
 */
export class PageLife {
    private leaving = false;
    private readonly calls: PageCalls;
    private readonly stopAll: () => void;

    constructor(calls: PageCalls, heartbeat: boolean) {
        this.calls = calls;
        const say = () => this.hello();
        const leave = () => this.leave();
        const back = (e: PageTransitionEvent) => e.persisted && ((this.leaving = false), this.hello());
        const timer = heartbeat ? window.setInterval(() => (this.hello(), calls.beat()), HEARTBEAT_MS) : 0;
        document.addEventListener("visibilitychange", say);
        window.addEventListener("pagehide", leave);
        window.addEventListener("pageshow", back);
        this.stopAll = () => {
            window.clearInterval(timer);
            document.removeEventListener("visibilitychange", say);
            window.removeEventListener("pagehide", leave);
            window.removeEventListener("pageshow", back);
        };
    }

    /** Hello, unless the page has said goodbye. */
    hello(): void {
        if (!this.leaving) this.calls.hello();
    }

    private leave(): void {
        if (this.leaving) return;
        this.leaving = true;
        this.calls.goodbye();
    }

    /** Stop the heartbeat and listeners, and say goodbye (once). */
    stop(): void {
        this.stopAll();
        this.leave();
    }
}

/** An id for one page's side of the channel (randomUUID needs a secure context). */
export function peerId(): string {
    return `${Date.now().toString(36)}-${Math.random().toString(36).slice(2, 10)}`;
}
