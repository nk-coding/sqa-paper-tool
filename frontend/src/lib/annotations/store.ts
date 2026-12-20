/**
 * Annotation state of the open project, shared by the Review panel (ADR 11), the Claims area,
 * the references tab and the Monaco annotation layer of every open editor. Owner: R5.
 *
 * - Data: comment threads, claims, pending suggestions; reloaded on project events
 *   (`comments`, `claims`, `suggestions`) while anything is attached.
 * - Focus: the annotation the user is looking at. The Review panel expands its row, editors
 *   draw it stronger, the PDF marks it; `nonce` re-triggers for the same item. Focusing with `show`
 *   (a Ctrl/Cmd+click on a highlight) opens the Review panel.
 * - `draft`: a selection turned into "new comment / claim / suggestion / needs evidence"; a comment or
 *   suggestion is written in a popover at the selection (`at`, DraftPopover), the others in the Review
 *   panel, which opens for them.
 * - Live ranges: where each open editor currently draws an annotation (not reactive), so a
 *   card can reveal the moved text instead of the anchor's last saved offsets. `placedIn(file)`
 *   (reactive) says an editor has placed that file's annotations against its synced text; until
 *   then nothing is drawn for it (an empty, unsynced model would put everything on line 1).
 * - `reattaching`: an orphaned/fuzzy annotation waiting for a new passage; while it is set the
 *   editors report their selection as `picked` (instead of opening the selection menu) and
 *   the Review panel shows old and new text side by side until the user confirms.
 * - Own tracked changes: each editor that tracks typing publishes its changes as a local layer
 *   (`setLocal`) over the server's list (`remote`), so `suggestions` shows them at once; deciding
 *   one first lets its editor save it (`localSync`). docs/develop/track-changes.md.
 */
import { defineStore } from "pinia";
import { computed, reactive, ref, shallowRef, triggerRef } from "vue";
import { errorText } from "@/lib/api";
import { createAnnotationsApi, type AnnotationsApi, type ProjectAuthSource } from "./api";
import type { AnnotKind, Placed, Range } from "./ranges";
import { reviewMargin } from "./margin";
import { confirmBody, type PickedPassage, type Reattach } from "./reattach";
import { mergeLocal, type LocalLayer } from "@/lib/trackChanges/overlay";
import type { Anchor, Claim, DecideAllResult, RangeBody, Suggestion, Thread } from "./types";

/** `needsEvidence`: mark the passage as needing evidence (listed in Verify until claims with evidence cover it). */
export type DraftKind = "comment" | "claim" | "suggest" | "needsEvidence";
export type DataKind = "threads" | "claims" | "suggestions";

export interface AttachSource extends ProjectAuthSource {
    onEvent(type: string, fn: (e: { type: string; data: Record<string, unknown> }) => void): () => void;
}

/** An editor that tracks typing: saves its unsaved changes and names the server id of a local one. */
export interface LocalSync {
    flush(): Promise<void>;
    /** The server id of `id` after saving (null: not this editor's, or gone). */
    resolve(id: string): string | null;
}

/** Where a draft's popover sits, read on every frame (viewport px); null: out of view. */
export type DraftAnchor = () => { left: number; top: number; bottom: number } | null;

export interface Draft {
    kind: DraftKind;
    range: RangeBody;
    quote: string;
    path: string;
    /** Written in a popover there (ADR 11 §4), not in the Review panel. */
    at?: DraftAnchor;
}

const DATA_OF: Record<AnnotKind, DataKind> = { thread: "threads", claim: "claims", suggestion: "suggestions" };
const EVENT_OF: Record<DataKind, string> = { threads: "comments", claims: "claims", suggestions: "suggestions" };
const RELOAD_DELAY_MS = 120;

export const useAnnotationsStore = defineStore("annotations", () => {
    const projectId = ref<string | null>(null);
    const threads = shallowRef<Thread[]>([]);
    const claims = shallowRef<Claim[]>([]);
    const remote = shallowRef<Suggestion[]>([]);
    const layers = shallowRef(new Map<string, LocalLayer>());
    const syncs = new Map<string, LocalSync>();
    const suggestions = computed(() => mergeLocal(remote.value, layers.value.values()));
    const error = ref<string | null>(null);
    const focus = ref<{ kind: AnnotKind; id: string; nonce: number } | null>(null);
    const draft = ref<Draft | null>(null);
    const reattaching = ref<Reattach | null>(null);
    const picked = ref<PickedPassage | null>(null);
    const pending = computed(() => suggestions.value.filter((s) => s.status === "pending"));

    let client: AnnotationsApi | null = null;
    let unsubscribe: (() => void)[] = [];
    let attached = 0;
    let nonce = 0;
    const timers = new Map<DataKind, ReturnType<typeof setTimeout>>();
    const live = new Map<string, Range>();
    /** The text under each placed item as the editor shows it now (the server's `anchor.quote` lags until
     * the next reload); reactive, so cards that compare it with the original update while you type. */
    const liveQuotes = reactive(new Map<string, string>());
    const placedFiles = shallowRef<ReadonlySet<string>>(new Set());

    const loaders: Record<DataKind, () => Promise<void>> = {
        threads: async () => void (threads.value = await api().threads.list()),
        claims: async () => void (claims.value = await api().claims.list()),
        suggestions: async () => void (remote.value = await api().suggestions.list("pending")),
    };

    function api(): AnnotationsApi {
        if (!client) throw new Error("annotations store is not attached to a project");
        return client;
    }

    async function reload(kind: DataKind): Promise<void> {
        if (!client) return;
        try {
            await loaders[kind]();
        } catch (err) {
            error.value = errorText(err);
        }
    }

    /** Reload soon; several events in a burst cost one request. */
    function schedule(kind: DataKind): void {
        clearTimeout(timers.get(kind));
        timers.set(kind, setTimeout(() => void reload(kind), RELOAD_DELAY_MS));
    }

    function reset(): void {
        unsubscribe.forEach((u) => u());
        unsubscribe = [];
        timers.forEach((t) => clearTimeout(t));
        timers.clear();
        live.clear();
        liveQuotes.clear();
        placedFiles.value = new Set();
        threads.value = [];
        claims.value = [];
        remote.value = [];
        layers.value = new Map();
        syncs.clear();
        focus.value = null;
        draft.value = null;
        reattaching.value = null;
        picked.value = null;
        error.value = null;
    }

    /** Start (or share) the project's data; the returned function releases it. */
    function attach(src: AttachSource, injected?: AnnotationsApi): () => void {
        if (projectId.value !== src.projectId || !client) {
            reset();
            projectId.value = src.projectId;
            client = injected ?? createAnnotationsApi(src);
            const kinds = Object.keys(EVENT_OF) as DataKind[];
            unsubscribe = kinds.map((k) => src.onEvent(EVENT_OF[k], () => schedule(k)));
            void Promise.all(kinds.map(reload));
        }
        attached++;
        let done = false;
        return () => {
            if (done) return;
            done = true;
            if (--attached > 0) return;
            reset();
            client = null;
            projectId.value = null;
        };
    }

    function focusItem(kind: AnnotKind, id: string, show = true): void {
        focus.value = { kind, id, nonce: ++nonce };
        if (show) void reviewMargin.setOpen(true);
    }

    function clearFocus(): void {
        focus.value = null;
    }

    /** A new item on a selection; `inMargin`: the Review panel opens to show its form (the Verify view
     *  shows the form itself; a draft with a popover anchor `at` is written there, the panel stays). */
    function startDraft(d: Draft, inMargin = true): void {
        cancelReattach();
        draft.value = d;
        if (inMargin && !d.at) void reviewMargin.setOpen(true);
    }

    /** An editor reports where it draws its file's annotations now (only once its text is synced), and
     * with `textOf` the text there. */
    function setLive(fileId: string, placed: readonly Placed[], textOf?: (from: number, to: number) => string): void {
        for (const p of placed) {
            live.set(p.id, { from: p.from, to: p.to });
            if (textOf) liveQuotes.set(p.id, textOf(p.from, p.to));
        }
        if (!placedFiles.value.has(fileId)) placedFiles.value = new Set([...placedFiles.value, fileId]);
    }

    /** The file's editor is gone: its positions are no longer live. */
    function dropLive(fileId: string): void {
        if (!placedFiles.value.has(fileId)) return;
        const next = new Set(placedFiles.value);
        next.delete(fileId);
        placedFiles.value = next;
    }

    const liveRange = (id: string): Range | null => live.get(id) ?? null;
    /** The live text of an item placed in an open editor, else null (use its anchor's quote). */
    const liveQuote = (id: string): string | null => liveQuotes.get(id) ?? null;
    /** An editor has placed the file's annotations against its synced text (reactive). */
    const placedIn = (fileId: string | null): boolean => !!fileId && placedFiles.value.has(fileId);

    /** An editor's own tracked changes (null: none any more). */
    function setLocal(owner: string, layer: LocalLayer | null, sync?: LocalSync): void {
        const next = layers.value;
        if (layer) next.set(owner, layer);
        else next.delete(owner);
        if (sync) syncs.set(owner, sync);
        else if (!layer) syncs.delete(owner);
        triggerRef(layers);
    }

    /** Save what the editors still hold; the server id of `id` (itself if no editor knows it). */
    async function flushLocal(id?: string): Promise<string | null> {
        await Promise.all([...syncs.values()].map((s) => s.flush()));
        if (!id) return null;
        for (const s of syncs.values()) {
            const real = s.resolve(id);
            if (real !== null) return real;
        }
        return id.startsWith("local:") ? null : id;
    }

    /** Accept or reject a pending suggestion (editors); the list refreshes either way. */
    async function decide(id: string, verdict: "accept" | "reject"): Promise<boolean> {
        try {
            const real = await flushLocal(id);
            if (!real) return false;
            await api().suggestions[verdict](real);
            return true;
        } catch (err) {
            error.value = errorText(err);
            return false;
        } finally {
            await reload("suggestions");
        }
    }

    /** Accept or reject all pending suggestions (of a file / an author) after saving own typing. */
    async function decideAll(verdict: "accept" | "reject", scope: { file_id?: string; author?: string } = {}): Promise<DecideAllResult | null> {
        try {
            await flushLocal();
            return await api().suggestions.decideAll(verdict, scope);
        } catch (err) {
            error.value = errorText(err);
            return null;
        } finally {
            await reload("suggestions");
        }
    }

    /** Wait for the user to select the new passage of an orphaned or fuzzy annotation. */
    function startReattach(r: Reattach): void {
        draft.value = null;
        reattaching.value = r;
        picked.value = null;
        focusItem(r.kind, r.id);
    }

    function cancelReattach(): void {
        reattaching.value = null;
        picked.value = null;
    }

    /** An editor's selection while re-attaching (ignored otherwise). */
    function pick(p: PickedPassage): void {
        if (reattaching.value) picked.value = p;
    }

    async function reanchor(kind: AnnotKind, id: string, range: RangeBody): Promise<boolean> {
        const a = api();
        const call = { thread: a.threads.reanchor, claim: a.claims.reanchor, suggestion: a.suggestions.reanchor }[kind];
        try {
            await call(id, range);
            return true;
        } catch (err) {
            error.value = errorText(err);
            return false;
        } finally {
            await reload(DATA_OF[kind]);
        }
    }

    /** Move the annotation being re-attached to the picked passage. */
    async function confirmReattach(): Promise<boolean> {
        const r = reattaching.value;
        const p = picked.value;
        if (!r || !p) return false;
        const ok = await reanchor(r.kind, r.id, p.range);
        if (ok) cancelReattach();
        return ok;
    }

    /** "Confirm position": a fuzzy anchor stays where it was found and becomes `ok`. */
    async function confirmPosition(kind: AnnotKind, id: string, anchor: Anchor): Promise<boolean> {
        const body = confirmBody(anchor);
        return body ? reanchor(kind, id, body) : false;
    }

    return {
        projectId, threads, claims, suggestions, remote, pending, error, focus, draft, reattaching, picked,
        api, attach, reload, schedule, decide, decideAll, setLocal, flushLocal, focusItem, clearFocus, startDraft, setLive, dropLive, liveRange, liveQuote, placedIn,
        startReattach, cancelReattach, pick, confirmReattach, confirmPosition,
    };
});
