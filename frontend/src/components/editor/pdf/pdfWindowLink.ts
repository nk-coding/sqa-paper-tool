/**
 * The PDF window's end of the protocol (lib/writing/pdfWindow.ts): says hello and goodbye, follows
 * the project's editor tabs, shows the mark of the one it talks to (`active`: focused last among
 * those whose PDF pane is mounted), and sends it double-clicks and selection drafts.
 */
import { computed, ref, shallowRef, type ComputedRef } from "vue";
import type { PdfMark } from "@/components/pdf/mark";
import type { PagePoint, PdfSelection } from "@/components/pdf/selection";
import type { DraftKind } from "@/lib/annotations/store";
import {
    EditorsSeen, HEARTBEAT_MS, openPdfChannel, peerId, type EditorHello, type PdfChannel, type PdfReveal, type PdfWindowMessage,
} from "@/lib/writing/pdfWindow";

export interface PdfWindowLinkOptions {
    projectId: string;
    /** The editor tab that opened the window (`?from=`), which it may bring to the front. */
    openerId: string | null;
    /** Where the reader is (sent with the goodbye, the editor's pane opens there). */
    page: () => number | null;
    onReveal: (reveal: PdfReveal) => void;
    onNotice: (key: string) => void;
    channel?: PdfChannel | null;
    now?: () => number;
}

export class PdfWindowLink {
    readonly id = peerId();
    readonly supported: boolean;
    /** The editor tab the window talks to. */
    readonly active = shallowRef<EditorHello | null>(null);
    /** The draft kinds the active editor tab offers for a selection. */
    readonly kinds: ComputedRef<DraftKind[]> = computed(() => this.active.value?.kinds ?? []);
    /** The compile target the active editor tab shows. */
    readonly target: ComputedRef<string | null> = computed(() => this.active.value?.target ?? null);
    private readonly opts: PdfWindowLinkOptions;
    private readonly channel: PdfChannel | null;
    private readonly now: () => number;
    private readonly seen = new EditorsSeen();
    /** Bumped on every message and heartbeat: `markFor` depends on the clock too. */
    private readonly tick = ref(0);
    private readonly stop: () => void;

    constructor(opts: PdfWindowLinkOptions) {
        this.opts = opts;
        this.now = opts.now ?? (() => Date.now());
        this.channel = opts.channel === undefined ? openPdfChannel(opts.projectId) : opts.channel;
        this.supported = !!this.channel;
        this.channel?.listen((msg) => this.receive(msg));
        this.stop = this.listen();
        this.hello();
    }

    /** Heartbeat, visibility and goodbye; returns the function that stops them. */
    private listen(): () => void {
        const hello = () => this.hello();
        const goodbye = () => this.goodbye(false);
        const timer = this.channel ? window.setInterval(() => (this.hello(), this.refresh()), HEARTBEAT_MS) : 0;
        window.addEventListener("pagehide", goodbye);
        document.addEventListener("visibilitychange", hello);
        return () => {
            window.clearInterval(timer);
            window.removeEventListener("pagehide", goodbye);
            document.removeEventListener("visibilitychange", hello);
            goodbye();
        };
    }

    /** Hello, also whenever the reader's page changed (the editor's pane takes over there). */
    hello(): void {
        this.channel?.post({ type: "window", id: this.id, hidden: document.hidden, page: this.opts.page() });
    }

    private goodbye(now: boolean): void {
        this.channel?.post({ type: "window-gone", id: this.id, page: this.opts.page(), now });
    }

    private refresh(): void {
        this.active.value = this.seen.active(this.now());
        this.tick.value++;
    }

    private receive(msg: PdfWindowMessage): void {
        if (this.seen.receive(msg, this.now())) this.hello();
        if (msg.type === "reveal" && msg.from === this.seen.active(this.now())?.id) this.opts.onReveal(msg.reveal);
        if (msg.type === "notice") this.opts.onNotice(msg.key);
        if (msg.type === "close") window.close();
        this.refresh();
    }

    /** Send to the active editor tab, and bring it to the front where the browser lets us; false without one. */
    private send(make: (to: string) => PdfWindowMessage): boolean {
        const to = this.active.value?.id;
        if (!to || !this.channel) return false;
        this.channel.post(make(to));
        this.focusEditor(to);
        return true;
    }

    /** Only the tab that opened the window can be brought to the front (window.opener). */
    private focusEditor(editorId: string): void {
        if (editorId !== this.opts.openerId) return;
        try {
            if (window.opener && !window.opener.closed) window.opener.focus();
        } catch {
            // gone, or not ours: nothing to do
        }
    }

    /** The active tab's mark when it belongs to `build` (reactive). */
    markFor(build: number | null): PdfMark | null {
        void this.tick.value;
        return this.seen.markFor(this.now(), build);
    }

    /** Inverse search in the active editor tab; false without one. */
    inverse(point: PagePoint, before: string, after: string): boolean {
        return this.send((to) => ({ type: "inverse", to, point, before, after }));
    }

    draft(kind: DraftKind, selection: PdfSelection): boolean {
        return this.send((to) => ({ type: "draft", to, kind, selection }));
    }

    /** "Show in the editor again": the editor tabs take the PDF back at once, the window closes. */
    reattach(): void {
        this.goodbye(true);
        window.close();
    }

    dispose(): void {
        this.stop();
        this.channel?.close();
    }
}
