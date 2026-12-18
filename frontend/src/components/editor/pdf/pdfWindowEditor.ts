/**
 * An editor tab's end of the PDF window protocol (lib/writing/pdfWindow.ts): opens the project's
 * PDF window, knows whether one is open (`detached`: the PDF pane gives its space to the editor),
 * sends the PDF pane's mark, forward-search boxes and notices there, and hands the window's
 * double-clicks and selection drafts to the pane (`serve`). Part of the editor session (session.ts).
 */
import { readonly, ref, type Ref } from "vue";
import type { PdfMark } from "@/components/pdf/mark";
import type { PagePoint, PdfSelection } from "@/components/pdf/selection";
import type { DraftKind } from "@/lib/annotations/store";
import {
    HEARTBEAT_MS, WindowsSeen, openPdfChannel, peerId, windowName, type PdfChannel, type PdfReveal, type PdfWindowMessage,
} from "@/lib/writing/pdfWindow";

/** What the PDF pane answers for the window. */
export interface PdfWindowHandlers {
    kinds: () => DraftKind[];
    inverse: (point: PagePoint, before: string, after: string) => void;
    draft: (kind: DraftKind, selection: PdfSelection) => void;
}

export interface PdfWindowEditorOptions {
    projectId: string;
    /** The window's address for an editor tab id (members `/p/:id/pdf`, guests `/s/:token/pdf`, `?from=` the id). */
    url: (editorId: string) => string;
    /** The compile target this tab shows. */
    target: () => string | null;
    channel?: PdfChannel | null;
    now?: () => number;
    /** Where this tab's focus events arrive (default: the tab's window). */
    focusTarget?: EventTarget;
    /** Opens the window (default `window.open`); null when the browser blocked it. */
    openWindow?: (url: string, name: string) => Window | null;
}

/** A window beside a typical screen: as tall as the screen, about one A4 page wide. */
function openBeside(url: string, name: string): Window | null {
    const height = window.screen?.availHeight || 900;
    const width = Math.min(window.screen?.availWidth || 900, Math.round(height * 0.8));
    return window.open(url, name, `popup,width=${width},height=${height}`);
}

export class PdfWindowEditor {
    readonly id = peerId();
    /** The browser has the channel the window needs. */
    readonly supported: boolean;
    private readonly opts: PdfWindowEditorOptions;
    private readonly channel: PdfChannel | null;
    private readonly now: () => number;
    private readonly seen = new WindowsSeen();
    private readonly open_ = ref(false);
    private handlers: PdfWindowHandlers | null = null;
    private focusedAt = 0;
    private popup: Window | null = null;
    private lastMark: PdfWindowMessage | null = null;
    private readonly stop: () => void;

    /** A PDF window of the project is open (or being opened): the PDF pane gives way. */
    readonly detached: Readonly<Ref<boolean>> = readonly(this.open_);

    constructor(opts: PdfWindowEditorOptions) {
        this.opts = opts;
        this.now = opts.now ?? (() => Date.now());
        this.channel = opts.channel === undefined ? openPdfChannel(opts.projectId) : opts.channel;
        this.supported = !!this.channel;
        this.focusedAt = document.hasFocus() ? this.now() : 0;
        this.channel?.listen((msg) => this.receive(msg));
        this.stop = this.listen(opts.focusTarget ?? window);
        this.announce();
    }

    /** Heartbeat, focus, visibility and goodbye; returns the function that stops them. */
    private listen(focusTarget: EventTarget): () => void {
        const focused = () => {
            this.focusedAt = this.now();
            this.announce();
        };
        const announce = () => this.announce();
        const goodbye = () => this.channel?.post({ type: "editor-gone", id: this.id });
        const timer = this.channel ? window.setInterval(() => (this.announce(), this.refresh()), HEARTBEAT_MS) : 0;
        focusTarget.addEventListener("focus", focused);
        document.addEventListener("visibilitychange", announce);
        window.addEventListener("pagehide", goodbye);
        return () => {
            window.clearInterval(timer);
            focusTarget.removeEventListener("focus", focused);
            document.removeEventListener("visibilitychange", announce);
            window.removeEventListener("pagehide", goodbye);
            goodbye();
        };
    }

    private refresh(): void {
        this.open_.value = this.seen.open(this.now());
    }

    private receive(msg: PdfWindowMessage): void {
        if (this.seen.receive(msg, this.now())) {
            this.announce();
            if (this.lastMark) this.channel?.post(this.lastMark);
        }
        if (msg.type === "inverse" && msg.to === this.id) this.handlers?.inverse(msg.point, msg.before, msg.after);
        if (msg.type === "draft" && msg.to === this.id) this.handlers?.draft(msg.kind, msg.selection);
        this.refresh();
    }

    /** Say hello (again): also when the draft kinds changed with the role. */
    announce(): void {
        const h = this.handlers;
        this.channel?.post({
            type: "editor",
            editor: { id: this.id, focusedAt: this.focusedAt, hidden: document.hidden, serving: !!h, target: this.opts.target(), kinds: h?.kinds() ?? [] },
        });
    }

    /** Open the window (or bring the one opened from here to the front); false when it was blocked. */
    open(): boolean {
        if (this.popup && !this.popup.closed && this.detached.value) return (this.popup.focus(), true);
        this.popup = (this.opts.openWindow ?? openBeside)(this.opts.url(this.id), windowName(this.opts.projectId));
        if (!this.popup) return false;
        this.seen.opening(this.now());
        this.refresh();
        this.popup.focus();
        return true;
    }

    /** Best effort: browsers focus another window only when this tab opened it. */
    focusWindow(): void {
        if (this.popup && !this.popup.closed) this.popup.focus();
    }

    /** "Show the PDF here again": every window closes, every editor tab of the project takes the PDF back. */
    reattach(): void {
        this.channel?.post({ type: "close" });
        this.seen.dismissAll(this.now());
        this.refresh();
    }

    /** Where the window's reader was last heard to be (once). */
    takeLastPage(): number | null {
        const p = this.seen.lastPage;
        this.seen.lastPage = null;
        return p;
    }

    /** The PDF pane answers the window from now on; returns the function that stops it. */
    serve(h: PdfWindowHandlers): () => void {
        this.handlers = h;
        this.announce();
        return () => {
            if (this.handlers === h) this.handlers = null;
            this.announce();
        };
    }

    /** The PDF pane's mark and the build it was found in (sent again to a window that says hello). */
    sendMark(build: number | null, mark: PdfMark | null): void {
        this.lastMark = { type: "mark", from: this.id, build, mark };
        if (this.detached.value) this.channel?.post(this.lastMark);
    }

    reveal(reveal: PdfReveal): void {
        this.channel?.post({ type: "reveal", from: this.id, reveal });
    }

    notice(key: string): void {
        this.channel?.post({ type: "notice", key });
    }

    dispose(): void {
        this.stop();
        this.channel?.close();
    }
}
