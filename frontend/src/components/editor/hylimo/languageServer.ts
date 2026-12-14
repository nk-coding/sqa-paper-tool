/**
 * The page's HyLiMo language servers and a small JSON-RPC client for them (adapted from note's
 * `plugin-hylimo/src/lib/language-server.ts`, MIT, same author; note talks LSP through CodeMirror,
 * this file is the client itself, because Monaco is driven directly in `document.ts`).
 *
 * HyLiMo wants two servers: the *primary* holds the documents, answers the editor and owns the
 * graphical edit protocol; the *secondary* only lays diagrams out, so a long layout never stalls
 * typing. They never talk to each other directly: every `remote/*` message is relayed here. Both
 * are shared by every diagram open in the page, started by the first one that needs them and
 * stopped a minute after the last one is gone ({@link acquireLanguageServer}).
 *
 * Our requests carry string ids (`sqa-<n>`), so they never collide with the servers' own.
 */
import {
    RemoteNotification, RemoteRequest, SetLanguageServerIdNotification,
} from "@hylimo/diagram-protocol";
import type { ApplyWorkspaceEditParams, TextDocumentEdit, TextEdit } from "vscode-languageserver-protocol";
import { RENDER_PDF } from "./defaults";
import type { PdfResult } from "./render";

interface JsonRpcMessage {
    jsonrpc: "2.0";
    id?: number | string;
    method?: string;
    params?: unknown;
    result?: unknown;
    error?: { code: number; message: string };
}

/** The part of `Worker` used here (named so the routing runs in tests without a browser). */
export interface MessagePort {
    postMessage(message: unknown): void;
    addEventListener(type: "message", listener: (event: { data: JsonRpcMessage }) => void): void;
    terminate(): void;
}

type Handler = (params: never) => void;
/** Applies a server's text edits to the editor that owns the document; false if it cannot. */
export type EditSink = (edits: TextEdit[]) => boolean;

const APPLY_EDIT = "workspace/applyEdit";
/** Server-to-client requests that only want an empty answer. */
const ACKNOWLEDGED = new Set(["client/registerCapability", "window/workDoneProgress/create", "workspace/configuration"]);

export class HylimoLanguageServer {
    /** Resolves once the primary answered `initialize`; rejects if it never does. */
    readonly ready: Promise<void>;
    private readonly primary: MessagePort;
    private readonly secondary: MessagePort;
    private readonly handlers = new Map<string, Set<Handler>>();
    private readonly sinks = new Map<string, EditSink>();
    private readonly pending = new Map<string, { resolve(v: unknown): void; reject(e: unknown): void }>();
    private nextId = 0;
    private disposed = false;
    /** Notifications sent before `initialize` was answered, in order; null once it was. */
    private queued: JsonRpcMessage[] | null = [];

    constructor(startWorker: () => MessagePort = defaultWorker) {
        this.primary = startWorker();
        this.secondary = startWorker();
        this.primary.addEventListener("message", (e) => void this.fromPrimary(e.data));
        this.secondary.addEventListener("message", (e) => void this.fromSecondary(e.data));
        this.post(this.secondary, { jsonrpc: "2.0", method: SetLanguageServerIdNotification.type.method, params: 1 });
        this.ready = this.send(this.primary, "initialize", { processId: null, rootUri: null, capabilities: {} }).then(() => {
            this.post(this.primary, { jsonrpc: "2.0", method: "initialized", params: {} });
            for (const message of this.queued ?? []) this.post(this.primary, message);
            this.queued = null;
        });
        this.ready.catch(() => undefined); // reported through `ready`
    }

    /**
     * A notification to the primary, in call order, held back until `initialize` was answered. Sent
     * synchronously after that: the `didChange` of a graphical edit must reach the server before
     * the edit's `applyEdit` answer, or the server computes the next step of a drag against the old
     * text (and writes a second `layout { }` block instead of moving the first).
     */
    notify(method: string, params: unknown): void {
        const message: JsonRpcMessage = { jsonrpc: "2.0", method, params };
        if (this.queued) this.queued.push(message);
        else this.post(this.primary, message);
    }

    /** A request to the primary, after `initialize`. */
    async request<T>(method: string, params: unknown): Promise<T> {
        await this.ready;
        return (await this.send(this.primary, method, params)) as T;
    }

    /** Renders a source to the paper's PDF in the layout worker. */
    renderPdf(source: string): Promise<PdfResult> {
        return this.send(this.secondary, RENDER_PDF, { source }) as Promise<PdfResult>;
    }

    /** Subscribes to a notification of the primary; returns the unsubscribe. */
    on<P>(method: string, handler: (params: P) => void): () => void {
        const set = this.handlers.get(method) ?? new Set<Handler>();
        this.handlers.set(method, set);
        set.add(handler as Handler);
        return () => set.delete(handler as Handler);
    }

    /** Where graphical edits of document `uri` are written; returns the detach. */
    attach(uri: string, sink: EditSink): () => void {
        this.sinks.set(uri, sink);
        return () => this.sinks.get(uri) === sink && this.sinks.delete(uri);
    }

    private async fromPrimary(message: JsonRpcMessage): Promise<void> {
        if (message.method !== undefined && message.id !== undefined) return this.answerPrimary(message);
        if (message.method === RemoteNotification.type.method) return this.post(this.secondary, message);
        if (message.method !== undefined) return this.dispatch(message);
        this.settle(message);
    }

    private async fromSecondary(message: JsonRpcMessage): Promise<void> {
        if (message.method === RemoteNotification.type.method) return this.post(this.primary, message);
        if (message.method === RemoteRequest.type.method && message.id !== undefined) {
            return this.relay(this.secondary, this.primary, message);
        }
        if (message.method === undefined) this.settle(message);
    }

    /** A request from the primary: relay to the secondary, write an edit, or acknowledge. */
    private async answerPrimary(message: JsonRpcMessage): Promise<void> {
        const id = message.id!;
        if (message.method === RemoteRequest.type.method) return this.relay(this.primary, this.secondary, message);
        if (message.method === APPLY_EDIT) {
            return this.post(this.primary, { jsonrpc: "2.0", id, result: { applied: this.applyEdit(message.params as ApplyWorkspaceEditParams) } });
        }
        if (ACKNOWLEDGED.has(message.method!)) return this.post(this.primary, { jsonrpc: "2.0", id, result: null });
        this.post(this.primary, { jsonrpc: "2.0", id, error: { code: -32601, message: `unhandled ${message.method}` } });
    }

    private async relay(from: MessagePort, to: MessagePort, message: JsonRpcMessage): Promise<void> {
        try {
            const result = await this.send(to, message.method!, message.params);
            this.post(from, { jsonrpc: "2.0", id: message.id, result });
        } catch (err) {
            this.post(from, { jsonrpc: "2.0", id: message.id, error: { code: -32603, message: String(err) } });
        }
    }

    /** A graphical edit: the server worked out the text, the editor owning the document writes it. */
    private applyEdit(params: ApplyWorkspaceEditParams): boolean {
        let applied = false;
        for (const change of params.edit.documentChanges ?? []) {
            if (!("edits" in change)) continue; // create/rename/delete: no files for those here
            const edit = change as TextDocumentEdit;
            const sink = this.sinks.get(edit.textDocument.uri);
            if (sink && sink(edit.edits.filter((e): e is TextEdit => "range" in e))) applied = true;
        }
        for (const [uri, edits] of Object.entries(params.edit.changes ?? {})) {
            if (this.sinks.get(uri)?.(edits)) applied = true;
        }
        return applied;
    }

    private dispatch(message: JsonRpcMessage): void {
        for (const handler of this.handlers.get(message.method!) ?? []) (handler as (p: unknown) => void)(message.params);
    }

    private send(port: MessagePort, method: string, params: unknown): Promise<unknown> {
        if (this.disposed) return Promise.reject(new Error("HyLiMo language server stopped"));
        const id = `sqa-${this.nextId++}`;
        return new Promise((resolve, reject) => {
            this.pending.set(id, { resolve, reject });
            this.post(port, { jsonrpc: "2.0", id, method, params });
        });
    }

    private settle(message: JsonRpcMessage): void {
        const request = typeof message.id === "string" ? this.pending.get(message.id) : undefined;
        if (!request) return;
        this.pending.delete(message.id as string);
        if (message.error) request.reject(new Error(message.error.message));
        else request.resolve(message.result);
    }

    private post(port: MessagePort, message: JsonRpcMessage): void {
        if (!this.disposed) port.postMessage(message);
    }

    dispose(): void {
        if (this.disposed) return;
        this.disposed = true;
        this.primary.terminate();
        this.secondary.terminate();
        for (const request of this.pending.values()) request.reject(new Error("HyLiMo language server stopped"));
        this.pending.clear();
    }
}

function defaultWorker(): MessagePort {
    return new Worker(new URL("./server.worker.ts", import.meta.url), { type: "module", name: "hylimo-language-server" }) as unknown as MessagePort;
}

export interface LanguageServerLease {
    readonly server: HylimoLanguageServer;
    release(): void;
}

/** How long the workers stay up after the last user (switching tabs must not restart them). */
const IDLE_SHUTDOWN_MS = 60_000;
let shared: { server: HylimoLanguageServer; users: number } | undefined;
let shutdown: ReturnType<typeof setTimeout> | undefined;

/** Starts the servers if they are not running and counts one more user. */
export function acquireLanguageServer(start?: () => MessagePort): LanguageServerLease {
    clearTimeout(shutdown);
    shutdown = undefined;
    shared ??= { server: new HylimoLanguageServer(start), users: 0 };
    const lease = shared;
    lease.users += 1;
    let released = false;
    return {
        server: lease.server,
        release() {
            if (released) return;
            released = true;
            lease.users -= 1;
            if (lease.users > 0 || shared !== lease) return;
            shutdown = setTimeout(() => {
                if (shared !== lease || lease.users > 0) return;
                shared = undefined;
                lease.server.dispose();
            }, IDLE_SHUTDOWN_MS);
        },
    };
}

let documents = 0;

/** A document uri per mounted editor (the server keys documents and diagram clients by it). */
export function documentUri(fileId: string): string {
    return `file:///${fileId}/${documents++}.hyl`;
}
