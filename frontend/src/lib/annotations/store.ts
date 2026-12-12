/**
 * Annotation state of the open project, shared by the review margin, the claims overview,
 * the references tab and the Monaco annotation layer of every open editor. Owner: R5.
 *
 * - Data: comment threads, claims, pending suggestions; reloaded on project events
 *   (`comments`, `claims`, `suggestions`) while anything is attached.
 * - Focus: the annotation the user is looking at. The margin moves its card to its line,
 *   editors draw it stronger; `nonce` re-triggers for the same item. Focusing with `show`
 *   (a click on a highlight) opens the review margin.
 * - `draft`: a selection turned into "new comment / claim / suggestion"; the margin opens and
 *   shows the form at the selection's line.
 * - Live ranges: where each open editor currently draws an annotation (not reactive), so a
 *   card can reveal the moved text instead of the anchor's last saved offsets.
 * - `reattaching`: an orphaned/fuzzy annotation waiting for a new passage; while it is set the
 *   editors report their selection as `picked` (instead of opening the selection menu) and
 *   the margin shows old and new text side by side until the user confirms.
 */
import { defineStore } from "pinia";
import { computed, ref, shallowRef } from "vue";
import { errorText } from "@/lib/api";
import { createAnnotationsApi, type AnnotationsApi, type ProjectAuthSource } from "./api";
import type { AnnotKind, Placed, Range } from "./ranges";
import { reviewMargin } from "./margin";
import { confirmBody, type PickedPassage, type Reattach } from "./reattach";
import type { Anchor, Claim, RangeBody, Suggestion, Thread } from "./types";

export type DraftKind = "comment" | "claim" | "suggest";
export type DataKind = "threads" | "claims" | "suggestions";

export interface AttachSource extends ProjectAuthSource {
    onEvent(type: string, fn: (e: { type: string; data: Record<string, unknown> }) => void): () => void;
}

export interface Draft {
    kind: DraftKind;
    range: RangeBody;
    quote: string;
    path: string;
}

const DATA_OF: Record<AnnotKind, DataKind> = { thread: "threads", claim: "claims", suggestion: "suggestions" };
const EVENT_OF: Record<DataKind, string> = { threads: "comments", claims: "claims", suggestions: "suggestions" };
const RELOAD_DELAY_MS = 120;

export const useAnnotationsStore = defineStore("annotations", () => {
    const projectId = ref<string | null>(null);
    const threads = shallowRef<Thread[]>([]);
    const claims = shallowRef<Claim[]>([]);
    const suggestions = shallowRef<Suggestion[]>([]);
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

    const loaders: Record<DataKind, () => Promise<void>> = {
        threads: async () => void (threads.value = await api().threads.list()),
        claims: async () => void (claims.value = await api().claims.list()),
        suggestions: async () => void (suggestions.value = await api().suggestions.list("pending")),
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
        threads.value = [];
        claims.value = [];
        suggestions.value = [];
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
        if (show) reviewMargin.setOpen(true);
    }

    function clearFocus(): void {
        focus.value = null;
    }

    function startDraft(d: Draft): void {
        cancelReattach();
        draft.value = d;
        reviewMargin.setOpen(true);
    }

    /** An editor reports where it draws its file's annotations now. */
    function setLive(placed: readonly Placed[]): void {
        for (const p of placed) live.set(p.id, { from: p.from, to: p.to });
    }

    const liveRange = (id: string): Range | null => live.get(id) ?? null;

    /** Accept or reject a pending suggestion (editors); the list refreshes either way. */
    async function decide(id: string, verdict: "accept" | "reject"): Promise<boolean> {
        try {
            await api().suggestions[verdict](id);
            return true;
        } catch (err) {
            error.value = errorText(err);
            return false;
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
        projectId, threads, claims, suggestions, pending, error, focus, draft, reattaching, picked,
        api, attach, reload, schedule, decide, focusItem, clearFocus, startDraft, setLive, liveRange,
        startReattach, cancelReattach, pick, confirmReattach, confirmPosition,
    };
});
