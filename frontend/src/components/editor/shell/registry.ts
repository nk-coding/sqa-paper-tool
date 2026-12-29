/**
 * The open editors of a project: Monaco editor, live Y.Text and awareness per file
 * (filled by CodeEditor.vue), plus the presence list: everyone in the project from the
 * `presence` project event once one arrived, else (older servers) the people in the
 * files open here, from every awareness.
 */
import { computed, shallowRef, type ComputedRef, type ShallowRef } from "vue";
import { groupPresence, type PresenceUser } from "@/lib/writing/presence";
import type { PresenceEntry } from "@/lib/writing/types";
import type * as Monaco from "monaco-editor";
import type * as Y from "yjs";

/** The subset of y-protocols' Awareness the shell uses. */
export interface AwarenessLike {
    clientID: number;
    getStates(): Map<number, Record<string, unknown>>;
    on(event: "change", fn: () => void): void;
    off(event: "change", fn: () => void): void;
}

export interface OpenEditor {
    editor: Monaco.editor.IStandaloneCodeEditor;
    ytext: Y.Text;
    awareness: AwarenessLike | null;
    /** Resolves once the document has its server content. */
    synced: Promise<void>;
}

export type { PresenceUser } from "@/lib/writing/presence";

function usersOf(fileId: string, awareness: AwarenessLike): { key: string; name: string; color: string; fileId: string }[] {
    const out = [];
    for (const [client, state] of awareness.getStates()) {
        if (client === awareness.clientID) continue;
        const user = state.user as { name?: string; color?: string } | undefined;
        if (user?.name) out.push({ key: user.name, name: user.name, color: user.color ?? "#64748b", fileId });
    }
    return out;
}

export class EditorRegistry {
    private readonly editors = new Map<string, OpenEditor>();
    private readonly unwatch = new Map<string, () => void>();
    private readonly waiting = new Map<string, ((e: OpenEditor) => void)[]>();
    private readonly selfName: string;
    /** From the files open here (fallback). */
    private readonly awarenessPresence: ShallowRef<PresenceUser[]> = shallowRef([]);
    /** Every connection of the project (`presence` event); null until one arrived. */
    readonly projectPresence: ShallowRef<PresenceEntry[] | null> = shallowRef(null);
    private readonly openFiles: ShallowRef<string[]> = shallowRef([]);
    readonly presence: ComputedRef<PresenceUser[]> = computed(() => {
        const entries = this.projectPresence.value;
        return entries ? groupPresence(entries, this.selfName, this.openFiles.value) : this.awarenessPresence.value;
    });

    constructor(selfName: string) {
        this.selfName = selfName;
    }

    get(fileId: string): OpenEditor | null {
        return this.editors.get(fileId) ?? null;
    }

    /** Resolves once every open editor has its server content, or after `limit` ms (offline). */
    async synced(limit: number): Promise<void> {
        let timer: ReturnType<typeof setTimeout> | undefined;
        const late = new Promise<void>((resolve) => (timer = setTimeout(resolve, limit)));
        await Promise.race([Promise.all([...this.editors.values()].map((e) => e.synced)), late]);
        clearTimeout(timer);
    }

    /** The editor of a file once it is open (now, or when CodeEditor registers it). */
    waitFor(fileId: string): Promise<OpenEditor> {
        const ed = this.get(fileId);
        if (ed) return Promise.resolve(ed);
        return new Promise((resolve) => this.waiting.set(fileId, [...(this.waiting.get(fileId) ?? []), resolve]));
    }

    register(fileId: string, editor: OpenEditor): void {
        this.unregister(fileId);
        this.editors.set(fileId, editor);
        for (const resolve of this.waiting.get(fileId) ?? []) resolve(editor);
        this.waiting.delete(fileId);
        const aw = editor.awareness;
        if (aw) {
            const fn = () => this.refreshPresence();
            aw.on("change", fn);
            this.unwatch.set(fileId, () => aw.off("change", fn));
        }
        this.refreshPresence();
    }

    unregister(fileId: string): void {
        this.unwatch.get(fileId)?.();
        this.unwatch.delete(fileId);
        if (this.editors.delete(fileId)) this.refreshPresence();
    }

    private refreshPresence(): void {
        this.openFiles.value = [...this.editors.keys()];
        const byName = new Map<string, PresenceUser>();
        for (const [fileId, ed] of this.editors) {
            if (!ed.awareness) continue;
            for (const u of usersOf(fileId, ed.awareness)) {
                const known = byName.get(u.key) ?? { name: u.name, color: u.color, files: [] };
                if (!known.files.includes(u.fileId)) known.files.push(u.fileId);
                byName.set(u.key, known);
            }
        }
        this.awarenessPresence.value = [...byName.values()].sort((a, b) => a.name.localeCompare(b.name));
    }
}
