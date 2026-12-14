/**
 * One draw.io frame as a message channel (`protocol.ts`): answers its `configure`, reports when it
 * is ready for a diagram and every change it saves, and turns an export request into a promise.
 * Messages count only from that frame's window and from our own origin (the web app is served by
 * us), so another frame or a page that frames this one cannot speak for it.
 */
import { DRAWIO_CONFIG, EXPORT_SVG, parseDrawioMessage, svgOfExport, type DrawioAction } from "./protocol";

export interface FrameHandlers {
    /** The editor is up and waits for a diagram (`load`). */
    ready(): void;
    /** A diagram sent with `load` is shown. */
    loaded?(): void;
    /** It saved: on every change (`autosave`) and on Ctrl+S (`save`). */
    changed(xml: string, kind: "autosave" | "save"): void;
    /** A merge of a newer version of the file failed (e.g. the XML has an error). */
    mergeFailed?(error: string): void;
}

interface Waiting {
    resolve(svg: string): void;
    reject(err: Error): void;
    timer: ReturnType<typeof setTimeout>;
}

/** An export that does not answer in this time failed (a broken diagram, a frame that went away). */
const EXPORT_TIMEOUT_MS = 30_000;

export class DrawioFrame {
    private readonly exports: Waiting[] = [];
    private readonly listener = (e: MessageEvent) => this.receive(e.source, e.origin, e.data);
    private readonly target: () => Window | null;
    private readonly handlers: FrameHandlers;
    private readonly origin: string;

    constructor(target: () => Window | null, handlers: FrameHandlers, origin: string = window.location.origin) {
        this.target = target;
        this.handlers = handlers;
        this.origin = origin;
        window.addEventListener("message", this.listener);
    }

    /** One incoming message (public for the guards). */
    receive(source: unknown, origin: string, data: unknown): void {
        const win = this.target();
        if (!win || source !== win || origin !== this.origin) return;
        const msg = parseDrawioMessage(data);
        if (!msg) return;
        if (msg.event === "configure") this.post({ action: "configure", config: DRAWIO_CONFIG });
        else if (msg.event === "init") this.handlers.ready();
        else if (msg.event === "load") this.handlers.loaded?.();
        else if (msg.event === "autosave" || msg.event === "save") this.handlers.changed(msg.xml, msg.event);
        else if (msg.event === "merge" && msg.error) this.handlers.mergeFailed?.(msg.error);
        else if (msg.event === "export") this.settleExport(msg.data);
    }

    post(action: DrawioAction): void {
        this.target()?.postMessage(JSON.stringify(action), this.origin);
    }

    load(xml: string, opts: { readOnly: boolean; dark: boolean }): void {
        this.post({ action: "load", xml, autosave: 1, ...opts });
    }

    merge(xml: string): void {
        this.post({ action: "merge", xml });
    }

    /** The diagram as SVG for the paper (`EXPORT_SVG`). Requests are answered in order. */
    exportSvg(): Promise<string> {
        return new Promise((resolve, reject) => {
            const timer = setTimeout(() => this.failExport(new Error("draw.io did not answer the export")), EXPORT_TIMEOUT_MS);
            this.exports.push({ resolve, reject, timer });
            this.post(EXPORT_SVG);
        });
    }

    private settleExport(data: string): void {
        const w = this.exports.shift();
        if (!w) return;
        clearTimeout(w.timer);
        w.resolve(svgOfExport(data));
    }

    private failExport(err: Error): void {
        const w = this.exports.shift();
        if (!w) return;
        clearTimeout(w.timer);
        w.reject(err);
    }

    dispose(): void {
        window.removeEventListener("message", this.listener);
        while (this.exports.length) this.failExport(new Error("draw.io frame closed"));
    }
}
