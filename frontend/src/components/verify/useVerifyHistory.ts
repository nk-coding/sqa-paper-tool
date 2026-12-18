/**
 * Verify's place in the project's back/forward history (docs/develop/navigation-history.md): the
 * selected item and a filter other than *To verify* live in the route query (`?item=…&filter=…`, kept
 * with `router.replace`, so walking the queue adds no entries and the address is a link to the claim);
 * the queue's scroll is the entry's view state (`provideView`), taken when the view is left. Back to
 * Verify the queue opens on that item and scroll (`viewOf`) instead of the first open claim.
 */
import { nextTick, onBeforeUnmount, watch, type Ref } from "vue";
import { onBeforeRouteLeave, useRoute, useRouter, type LocationQuery } from "vue-router";
import { VERIFY_FILTERS, type VerifyFilter } from "@/lib/annotations/types";
import { useNavHistory } from "@/stores/navHistory";
import type { QueueStart, useVerifyQueue } from "./useVerifyQueue";

const DEFAULT_FILTER: VerifyFilter = "open";

/** The queue's start from a route query. */
export function queueStart(query: LocationQuery): QueueStart {
    const item = typeof query.item === "string" && query.item ? query.item : null;
    const filter = VERIFY_FILTERS.find((f) => f === query.filter) ?? null;
    return { item, filter };
}

/** The query for an item and filter (the default filter left out), other keys kept. */
export function queueQuery(query: LocationQuery, item: string | null, filter: VerifyFilter): LocationQuery {
    const out: LocationQuery = { ...query };
    delete out.item;
    delete out.filter;
    if (item) out.item = item;
    if (filter !== DEFAULT_FILTER) out.filter = filter;
    return out;
}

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

    watch([() => q.current.value?.id ?? null, q.filter], ([item, filter]) => {
        if (route.path !== path) return;
        const query = queueQuery(route.query, item, filter);
        if (query.item !== route.query.item || query.filter !== route.query.filter) void router.replace({ query });
    });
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
