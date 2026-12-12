/**
 * Keeping the Verify queue current without reloading it on every `claims` event
 * (docs/develop/claim-verification.md, "Large queues"). Events name the claim (or statement)
 * they are about; a burst of them is collected (debounced, but never longer than `maxWaitMs`) and
 * the named items are fetched in one request (`GET /verify?ids=…`, whose counts are those of the
 * whole queue) and replaced in place. Whatever an update cannot place — a new item, an event
 * without an id, counts that no longer add up — reloads the queue. One request at a time: events
 * that arrive meanwhile wait for the next one.
 */
import type { VerifyItem, VerifyQueue } from "./types";

/** Items one update may fetch (the server's `MAX_IDS`); more reload the queue. */
export const MAX_UPDATE_IDS = 200;

/**
 * The queue with `fresh` (the server's current version of the `asked` items) merged in; null if it
 * cannot be merged and the queue must be reloaded. The queue holds every item (filter `all`), so
 * its length must equal `counts.all` afterwards.
 */
export function mergeQueue(queue: VerifyQueue, asked: ReadonlySet<string>, fresh: VerifyQueue): VerifyQueue | null {
    const byId = new Map(fresh.items.map((i) => [String(i.id), i]));
    const known = new Set(queue.items.map((i) => String(i.id)));
    if ([...byId.keys()].some((id) => !known.has(id))) return null; // new: its place is the server's to say
    const items: VerifyItem[] = [];
    for (const item of queue.items) {
        const id = String(item.id);
        if (!asked.has(id)) items.push(item);
        else if (byId.has(id)) items.push(byId.get(id)!);
        // asked and absent: deleted, dismissed or covered
    }
    if (items.length !== fresh.counts.all) return null;
    return { ...queue, items, counts: fresh.counts };
}

/** The item an event is about, or null when it names none (a reload then). */
export function eventItem(data: Record<string, unknown> | undefined): string | null {
    const id = data?.claim_id ?? data?.statement_id;
    return typeof id === "string" && id && id !== "*" ? id : null;
}

export interface QueueUpdater {
    /** An event or a local change about `id` (null: reload the whole queue). */
    note(id: string | null): void;
    /** Drop pending work (the view is gone). */
    stop(): void;
}

/** Debounces notes and runs `reload()` or `update(ids)`, one at a time. */
export function createQueueUpdater(run: { reload: () => Promise<void>; update: (ids: Set<string>) => Promise<boolean> }, delayMs = 250, maxWaitMs = 1000): QueueUpdater {
    let ids = new Set<string>();
    let all = false;
    let timer: ReturnType<typeof setTimeout> | undefined;
    let firstAt = 0;
    let busy = false;

    async function flush(): Promise<void> {
        timer = undefined;
        if (busy) return;
        const [wantAll, wanted] = [all || ids.size > MAX_UPDATE_IDS, ids];
        [all, ids, firstAt] = [false, new Set(), 0];
        if (!wantAll && !wanted.size) return;
        busy = true;
        try {
            if (wantAll || !(await run.update(wanted))) await run.reload();
        } finally {
            busy = false;
            if (all || ids.size) schedule();
        }
    }

    function schedule(): void {
        const now = Date.now();
        firstAt ||= now;
        clearTimeout(timer);
        timer = setTimeout(() => void flush(), Math.max(0, Math.min(delayMs, firstAt + maxWaitMs - now)));
    }

    return {
        note(id) {
            if (id) ids.add(id);
            else all = true;
            schedule();
        },
        stop() {
            clearTimeout(timer);
            [all, ids] = [false, new Set()];
        },
    };
}
