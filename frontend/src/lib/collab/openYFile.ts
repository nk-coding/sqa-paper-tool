/**
 * Live document of one project text file: a Y.Doc synced over the y-websocket protocol with
 * `GET /api/projects/{projectId}/ws/{fileId}` (root Y.Text "content").
 *
 * Guests pass their share token (and display name); the server drops document updates of
 * viewers/commenters, so their editors must be read-only. The server closes with 4401
 * (no access) or 4404 (not a text file of the project); the provider then stops
 * reconnecting and emits `connection-close`.
 */
import * as Y from "yjs";
import { WebsocketProvider } from "y-websocket";
import { BASE_PATH } from "@/lib/basePath";
import type { Awareness } from "y-protocols/awareness";

export interface CollabUser {
    name: string;
    color: string;
    colorLight?: string;
}

export interface OpenYFileOptions {
    shareToken?: string | null;
    guestName?: string | null;
    user: CollabUser;
    /** Defaults to the page's origin (ws:// or wss://) plus the app's path prefix. */
    wsBase?: string;
}

export interface YFile {
    doc: Y.Doc;
    ytext: Y.Text;
    provider: WebsocketProvider;
    awareness: Awareness;
    /** Resolves after the first full sync with the server; rejects if destroyed before. */
    synced: Promise<void>;
    destroy(): void;
}

export function defaultWsBase(loc: Pick<Location, "protocol" | "host"> = window.location, base: string = BASE_PATH): string {
    return `${loc.protocol === "https:" ? "wss" : "ws"}://${loc.host}${base}`;
}

function wsParams(opts: OpenYFileOptions): Record<string, string> {
    const params: Record<string, string> = {};
    if (opts.shareToken) params.share = opts.shareToken;
    if (opts.shareToken && opts.guestName) params.guest = opts.guestName;
    return params;
}

/** Light variant of a hex colour for selections (`user.colorLight`, for presence UIs that want a tint). */
function lighten(color: string): string {
    return /^#[0-9a-f]{6}$/i.test(color) ? `${color}33` : color;
}

export function openYFile(projectId: string, fileId: string, opts: OpenYFileOptions): YFile {
    const doc = new Y.Doc();
    const ytext = doc.getText("content");
    const base = `${opts.wsBase ?? defaultWsBase()}/api/projects/${encodeURIComponent(projectId)}/ws`;
    // No BroadcastChannel: every update goes through the server, which checks the writer's role.
    const provider = new WebsocketProvider(base, fileId, doc, { params: wsParams(opts), disableBc: true });
    const awareness = provider.awareness;
    awareness.setLocalStateField("user", { ...opts.user, colorLight: opts.user.colorLight ?? lighten(opts.user.color) });

    let settle: { resolve: () => void; reject: (e: Error) => void } | null = null;
    const synced = new Promise<void>((resolve, reject) => {
        settle = { resolve, reject };
    });
    synced.catch(() => undefined); // destroying before sync is not an error for callers that never await
    const onSync = (isSynced: boolean) => {
        if (isSynced) settle?.resolve();
    };
    provider.on("sync", onSync);
    if (provider.synced) settle!.resolve();

    return {
        doc, ytext, provider, awareness, synced,
        destroy() {
            provider.off("sync", onSync);
            settle?.reject(new Error("closed"));
            awareness.setLocalState(null);
            provider.destroy();
            doc.destroy();
        },
    };
}
