/**
 * Verify's place in the project's back/forward history (docs/develop/navigation-history.md): the
 * selected item, a filter other than *To verify* and the narrowing (the group switch, the checker's
 * status and the file, when set) live in the route query (`?item=…&filter=…&scope=…&checker=…&file=…`,
 * kept with `router.replace`, so walking the queue adds no entries and the address is a link to the
 * claim as it was shown; `scope`, not `group`: `?group=` is a notification's one-off link);
 * the queue's scroll is the entry's view state (`provideView`), taken when the view is left. Back to
 * Verify the queue opens on that item and scroll (`viewOf`) instead of the first open claim.
 */
import { nextTick, onBeforeUnmount, watch, type Ref } from "vue";
import { onBeforeRouteLeave, useRoute, useRouter, type LocationQuery } from "vue-router";
import { ALL_GROUPS } from "@/lib/annotations/groups";
import { CHECKER_FILTERS, type CheckerFilter } from "@/lib/annotations/claimFilters";
import { QUEUE_FILTERS, type QueueFilter } from "@/lib/annotations/types";
import { useNavHistory } from "@/stores/navHistory";
import type { QueueStart, useVerifyQueue } from "./useVerifyQueue";

const DEFAULT_FILTER: QueueFilter = "open";

/** The group switch, the checker's status and the file the queue is narrowed to. */
export interface QueueNarrowing {
    scope: string;
    status: CheckerFilter | null;
    file: string | null;
}
const WHOLE: QueueNarrowing = { scope: ALL_GROUPS, status: null, file: null };

const text = (v: unknown): string | null => (typeof v === "string" && v ? v : null);

/** The queue's start from a route query. `filter=disagrees` (a link from before it moved into the
 *  checker select) opens every claim the checker doubts. */
export function queueStart(query: LocationQuery): Required<QueueStart> {
    const doubted = query.filter === "disagrees";
    return {
        item: text(query.item),
        filter: doubted ? "all" : (QUEUE_FILTERS.find((f) => f === query.filter) ?? null),
        scope: text(query.scope) ?? ALL_GROUPS,
        status: doubted ? "disagrees" : (CHECKER_FILTERS.find((s) => s === query.checker) ?? null),
        file: text(query.file),
    };
}

/** The query for an item, filter and narrowing (defaults left out), other keys kept. */
export function queueQuery(query: LocationQuery, item: string | null, filter: QueueFilter, n: QueueNarrowing = WHOLE): LocationQuery {
    const out: LocationQuery = { ...query };
    for (const key of ["item", "filter", "scope", "checker", "file"]) delete out[key];
    if (item) out.item = item;
    if (filter !== DEFAULT_FILTER) out.filter = filter;
    if (n.scope !== ALL_GROUPS) out.scope = n.scope;
    if (n.status) out.checker = n.status;
    if (n.file) out.file = n.file;
    return out;
}

const QUERY_KEYS = ["item", "filter", "scope", "checker", "file"] as const;

interface QueueScroller {
    scrollTop(): number;
    restore(top: number | null): void;
}

export function useVerifyHistory(q: ReturnType<typeof useVerifyQueue>, list: Ref<QueueScroller | null>): void {
    const route = useRoute();
    const router = useRouter();
    const nav = useNavHistory();
    const path = route.path;
    const saved = nav.viewOf(path);

    const place = () => ({
        item: q.current.value?.id ?? null,
        filter: q.filter.value,
        narrowing: { scope: q.scope.value, status: q.refine.status, file: q.refine.file },
    });
    watch(place, ({ item, filter, narrowing }) => {
        if (route.path !== path) return;
        const query = queueQuery(route.query, item, filter, narrowing);
        if (QUERY_KEYS.some((k) => query[k] !== route.query[k])) void router.replace({ query });
    }, { deep: true });
    onBeforeUnmount(nav.provideView(path, () => ({ queueTop: list.value?.scrollTop() ?? 0 })));
    onBeforeRouteLeave(() => nav.record("track")); // the entry left keeps the scroll it had

    // Once the queue is there: the scroll the entry had, else the current row in view.
    let restored = false;
    watch(() => !q.loading.value && !!list.value, async (ready) => {
        if (!ready || restored) return;
        restored = true;
        await nextTick();
        list.value?.restore(typeof saved?.queueTop === "number" ? saved.queueTop : null);
    }, { immediate: true });
}
