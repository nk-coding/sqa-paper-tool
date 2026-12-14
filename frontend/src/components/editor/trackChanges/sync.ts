/**
 * Saving the own tracked changes of one file: new ones are created (`tracked`), grown ones revised,
 * vanished ones withdrawn — one pass at a time, a short while after the last keystroke, and at once
 * before a decision or when the tab closes. A change the server no longer has as pending (someone
 * accepted or rejected it, or it went stale) is dropped here; other failures are retried by the next
 * pass. docs/develop/track-changes.md.
 */
import { ApiError, errorText } from "@/lib/api";
import type { AnnotationsApi } from "@/lib/annotations/api";
import type { RangeBody } from "@/lib/annotations/types";
import type { Entry } from "./entries";

export const SAVE_DELAY_MS = 600;

export interface SyncState {
    entries: Entry[];
    /** Server ids to withdraw. */
    withdraw: Set<string>;
    /** Server ids hidden from the list (withdrawn here, the server may still list them). */
    hidden: Set<string>;
}

export interface SyncHooks {
    api(): AnnotationsApi["suggestions"];
    range(e: Entry): RangeBody;
    /** Something changed that the editors should show (ids, dropped entries). */
    changed(): void;
    error(message: string): void;
}

/** The server says this change is no longer the author's pending one. */
const gone = (err: unknown) => err instanceof ApiError && [403, 404, 409, 422].includes(err.status);

async function saveEntry(st: SyncState, hooks: SyncHooks, e: Entry): Promise<void> {
    e.dirty = false;
    const key = e.key;
    try {
        if (!e.id) {
            const made = await hooks.api().create(hooks.range(e), e.text, undefined, true);
            const cur = st.entries.find((x) => x.key === key);
            if (cur) cur.id = made.id;
            else st.withdraw.add(made.id); // removed while it was being created
            return;
        }
        const out = await hooks.api().revise(e.id, e.text, hooks.range(e));
        if (out.status === "withdrawn") st.entries = st.entries.filter((x) => x.key !== key);
    } catch (err) {
        if (gone(err)) st.entries = st.entries.filter((x) => x.key !== key);
        else {
            e.dirty = true;
            hooks.error(errorText(err));
        }
    }
}

async function withdrawAll(st: SyncState, hooks: SyncHooks): Promise<void> {
    for (const id of [...st.withdraw]) {
        try {
            await hooks.api().withdraw(id);
        } catch (err) {
            if (!gone(err)) {
                hooks.error(errorText(err));
                continue;
            }
        }
        st.withdraw.delete(id);
    }
}

/** One pass over everything unsaved. */
export async function syncPass(st: SyncState, hooks: SyncHooks): Promise<void> {
    await withdrawAll(st, hooks);
    for (const e of st.entries.filter((x) => x.dirty)) {
        // The entry may have been replaced by a newer version of the same change meanwhile.
        const cur = st.entries.find((x) => x.key === e.key);
        if (cur?.dirty) await saveEntry(st, hooks, cur);
    }
    hooks.changed();
}

/** Serialised passes: `run()` queues one and resolves when it (and those before) are done. */
export function syncQueue(pass: () => Promise<void>) {
    let chain: Promise<void> = Promise.resolve();
    let timer: ReturnType<typeof setTimeout> | undefined;
    const run = () => {
        clearTimeout(timer);
        chain = chain.then(pass, pass);
        return chain;
    };
    return {
        run,
        soon: () => {
            clearTimeout(timer);
            timer = setTimeout(() => void run(), SAVE_DELAY_MS);
        },
        cancel: () => clearTimeout(timer),
    };
}
