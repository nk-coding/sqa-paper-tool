/**
 * State of the Verify mode (docs/guide/verifying-claims.md): the project's queue of claims and
 * passages marked as needing evidence in reading order, the filter, the current item and what can be done to it.
 * Decisions go to the server and update the item in place, then the view moves on to the next item
 * the filter still lists. Project events (`claims`) update the items they name in place (a burst
 * in one request, lib/annotations/verifyQueueUpdates.ts) or reload the queue, keeping the current item.
 * The order is the one on screen: `arrange` ("group by group", useVerifyGroups) re-sorts the list and
 * hides the items of folded groups from walking (S, →, ←, the move on after a decision). Beside the
 * review filter and the group switch, `refine` narrows by the checker's status and the file
 * (lib/annotations/claimFilters.ts); counts then are counted here over the loaded items.
 */
import { computed, onBeforeUnmount, reactive, ref, shallowRef, watch } from "vue";
import { useAnnotations } from "@/components/editor/annotations/useAnnotations";
import { errorText } from "@/lib/api";
import { isRefined, matchesRefine, type ClaimRefine } from "@/lib/annotations/claimFilters";
import { ALL_GROUPS, inScope, stepThrough } from "@/lib/annotations/groups";
import { matchesFilter, nextAfter, progress } from "@/lib/annotations/review";
import { VERIFY_FILTERS, type Claim, type QueueFilter, type ReviewState, type VerifyItem, type VerifyQueue } from "@/lib/annotations/types";
import { createQueueUpdater, eventItem, mergeQueue } from "@/lib/annotations/verifyQueueUpdates";

/** Counts like the server's (`verify_queue.counts`) over loaded items. */
function scopedCounts(items: readonly VerifyItem[]): VerifyQueue["counts"] {
    const claims = items.filter((i) => i.type === "claim");
    const out = Object.fromEntries(VERIFY_FILTERS.map((f) => [f, items.filter((i) => matchesFilter(i, f)).length]));
    return { ...out, claims: claims.length, statements: items.length - claims.length,
        done: claims.filter((i) => i.type === "claim" && i.review?.status === "verified").length } as VerifyQueue["counts"];
}

/** How the list is shown: its order, and which items are folded away (not walked through). */
export interface QueueArrangement {
    order: (items: VerifyItem[]) => VerifyItem[];
    hidden: (item: VerifyItem) => boolean;
}

/** Where the queue opens: the item, filter and narrowing of the route (back/forward, a link to a claim). */
export interface QueueStart {
    item?: string | null;
    filter?: QueueFilter | null;
    scope?: string;
    status?: ClaimRefine["status"];
    file?: string | null;
}

export function useVerifyQueue(start: QueueStart = {}) {
    const a = useAnnotations();
    const api = () => a.store.api();
    const queue = shallowRef<VerifyQueue | null>(null);
    const filter = ref<QueueFilter>(start.filter ?? "open");
    /** The checker's status and the file (the Claims area's narrowing beside the review filter). */
    const refine = reactive<ClaimRefine>({ status: start.status ?? null, file: start.file ?? null });
    /** The group switch: every item, one validation group (its id) or the ungrouped ones. */
    const scope = ref<string>(start.scope ?? ALL_GROUPS);
    const currentId = ref<string | null>(start.item ?? null);
    const error = ref<string | null>(null);
    const busy = ref(false);
    const loading = ref(true);
    const arrange = shallowRef<QueueArrangement | null>(null);
    const hidden = (i: VerifyItem) => !!arrange.value?.hidden(i);

    /** The items of the group switch's scope and the refinement (all loaded: counts per scope stay exact). */
    const scoped = computed(() => (queue.value?.items ?? []).filter((i) => inScope(i, scope.value) && matchesRefine(i, refine)));
    const listed = (i: VerifyItem) => matchesFilter(i, filter.value) && inScope(i, scope.value) && matchesRefine(i, refine);
    /** The filtered list in the order shown; the current item stays listed after a decision until the view moves on. */
    const items = computed(() => {
        const list = scoped.value.filter((i) => matchesFilter(i, filter.value) || i.id === currentId.value);
        return arrange.value ? arrange.value.order(list) : list;
    });
    const index = computed(() => Math.max(0, items.value.findIndex((i) => i.id === currentId.value)));
    const current = computed<VerifyItem | null>(() => items.value[index.value] ?? null);
    /** The server's counts for the whole queue; within one group or refined counted here over the loaded items. */
    const counts = computed(() => (scope.value === ALL_GROUPS && !isRefined(refine) ? (queue.value?.counts ?? null) : scopedCounts(scoped.value)));
    const done = computed(() => progress(counts.value ? { counts: counts.value } : null));

    async function load(): Promise<void> {
        try {
            queue.value = await api().verify.queue("all");
            error.value = null;
            const shown = items.value;
            if (!shown.some((i) => i.id === currentId.value)) currentId.value = shown[0]?.id ?? null;
        } catch (err) {
            error.value = errorText(err);
        } finally {
            loading.value = false;
        }
    }

    /** Fetch just `ids` and merge them in; false if the queue has to be reloaded instead. */
    async function update(ids: Set<string>): Promise<boolean> {
        const q = queue.value;
        if (!q) return false;
        try {
            const merged = mergeQueue(q, ids, await api().verify.items([...ids]));
            if (!merged) return false;
            queue.value = merged;
            error.value = null;
            return true;
        } catch {
            return false;
        }
    }

    const updater = createQueueUpdater({ reload: load, update });
    /** Refresh the item `id` (and the counts) soon; null: the whole queue. */
    const refresh = (id: string | null) => updater.note(id);
    const off = a.ctx.onEvent("claims", (e) => refresh(eventItem(e.data)));
    onBeforeUnmount(() => {
        off();
        updater.stop();
    });
    watch([filter, scope, () => refine.status, () => refine.file], () => {
        if (current.value && listed(current.value)) return;
        currentId.value = items.value.find((i) => listed(i) && !hidden(i))?.id ?? items.value.find(listed)?.id ?? null;
    });

    function go(step: number): void {
        if (items.value.length) currentId.value = stepThrough(items.value, current.value?.id ?? null, step, hidden);
    }

    /** Move on from the current item to the next one the filter still lists (outside folded groups, if any is). */
    function advance(): void {
        const list = items.value;
        const other = (i: VerifyItem) => i.id !== currentId.value && listed(i);
        const pick = (ok: (i: VerifyItem) => boolean) => {
            const next = list[nextAfter(list, index.value, ok)];
            return next && ok(next) ? next.id : null;
        };
        currentId.value = pick((i) => other(i) && !hidden(i)) ?? pick(other);
    }

    function replace(updated: VerifyItem): void {
        const q = queue.value;
        if (!q) return;
        queue.value = { ...q, items: q.items.map((i) => (i.id === updated.id ? updated : i)) };
    }

    async function guarded(fn: () => Promise<unknown>): Promise<boolean> {
        busy.value = true;
        error.value = null;
        try {
            await fn();
            return true;
        } catch (err) {
            error.value = errorText(err);
            return false;
        } finally {
            busy.value = false;
        }
    }

    async function review(state: ReviewState, note?: string): Promise<void> {
        const item = current.value;
        if (!item || item.type !== "claim") return;
        const ok = await guarded(async () => {
            const claim = await api().claims.review(item.id, state, item.fingerprint, note);
            replace({ ...claim, type: "claim", context: item.context });
        });
        if (ok && state !== "unverified") advance();
        refresh(item.id); // counts and progress; after a 409 `moved` the claim as it is now
    }

    /** Remove the current needs-evidence mark (the text stays). */
    async function removeMark(): Promise<void> {
        const item = current.value;
        if (!item || item.type !== "statement") return;
        if (await guarded(() => api().verify.removeMark(item.id))) {
            advance();
            refresh(item.id);
        }
    }

    /** Link evidence (a paper item, or a source address with no key): to the claim, or (an unsupported
     *  statement) as a new claim on its sentence. */
    async function addEvidence(paper: string, itemKey: string): Promise<void> {
        const item = current.value;
        if (!item) return;
        await guarded(async () => {
            if (item.type === "claim") {
                const claim: Claim = await api().claims.addEvidence(item.id, paper, itemKey);
                replace({ ...claim, type: "claim", context: item.context });
            } else {
                const a = item.anchor;
                const made = await api().claims.create({ file_id: a.file_id!, start: a.start, end: a.end }, undefined, undefined, [{ paper, item_key: itemKey || undefined }]);
                currentId.value = made.id;
            }
        });
        refresh(item.type === "claim" ? item.id : null); // a new claim's place in the queue is the server's
    }

    void load();
    return {
        a, queue, filter, refine, currentId, scope, arrange, items, index, current, counts, done, error, busy, loading,
        load, refresh, go, advance, replace, guarded, review, removeMark, addEvidence,
    };
}
