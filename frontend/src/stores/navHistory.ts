/**
 * The project's navigation history (back/forward like VS Code; docs/develop/navigation-history.md).
 * One history per project, in memory for the browser tab. The project shell attaches itself as the
 * host (where the user is, how to go back there; components/layout/useNavHistoryBinding.ts); every
 * other part only reports:
 *
 * - `useNavHistory().jump(action)` around a jump that moves the user (records the place left, runs
 *   the action, records the place reached as one new entry);
 * - `useNavHistory().recordJump()` right before a jump that arrives on its own (the next change of
 *   location becomes a new entry, e.g. the PDF page after a forward search);
 * - `useNavHistory().record(mode)` when the location changed (route, tab, cursor; modes in lib/navHistory.ts).
 *
 * Restoring an entry never records one.
 */
import { defineStore } from "pinia";
import { computed, nextTick, ref } from "vue";
import {
    emptyNav, followBrowser, NAV_JUMP_MS, recordAt, stepTarget, type NavLocation, type NavState, type RecordMode,
} from "@/lib/navHistory";

/** The project shell: where the user is now, and how to get back to an entry. */
export interface NavHost {
    here(): NavLocation | null;
    restore(loc: NavLocation): Promise<void>;
}

/** A jump or a restore that never settles (an editor that does not load) stops waiting after this. */
const SETTLE_LIMIT_MS = 4000;

function settle(work: Promise<unknown>): Promise<unknown> {
    return Promise.race([work.catch(() => undefined), new Promise((r) => window.setTimeout(r, SETTLE_LIMIT_MS))]);
}

export const useNavHistory = defineStore("navHistory", () => {
    const saved = new Map<string, NavState>();
    const projectId = ref<string | null>(null);
    const state = ref<NavState>(emptyNav());
    let host: NavHost | null = null;
    /** Jumps and restores in flight: the changes they cause are not recorded one by one. */
    let busy = 0;

    const canBack = computed(() => state.value.index > 0);
    const canForward = computed(() => state.value.index < state.value.entries.length - 1);

    /** The shell of `id` is the host now (its history is kept while another project is open). */
    function attach(id: string, h: NavHost): () => void {
        if (projectId.value !== id) {
            if (projectId.value) saved.set(projectId.value, state.value);
            state.value = saved.get(id) ?? emptyNav();
            projectId.value = id;
        }
        host = h;
        return () => {
            if (host === h) host = null;
        };
    }

    function here(): NavLocation | null {
        return busy ? null : (host?.here() ?? null);
    }

    function record(mode: RecordMode = "auto"): void {
        const loc = here();
        if (loc) recordAt(state.value, loc, mode, Date.now());
    }

    function recordJump(): void {
        state.value.jumpUntil = 0;
        record("auto");
        state.value.jumpUntil = Date.now() + NAV_JUMP_MS;
    }

    async function hold(work: () => unknown): Promise<void> {
        busy++;
        try {
            await settle(Promise.resolve().then(work));
            await nextTick();
        } finally {
            busy--;
        }
    }

    async function jump(action: () => unknown): Promise<void> {
        record("auto");
        await hold(action);
        record("jump");
    }

    /** The browser's own back/forward button arrived somewhere inside the project. */
    function follow(direction: "back" | "forward"): void {
        const loc = here();
        if (loc) followBrowser(state.value, loc, direction, Date.now());
    }

    async function go(delta: number): Promise<void> {
        const target = stepTarget(state.value, delta);
        const h = host;
        if (target === null || !h) return;
        record("track");
        state.value.index = target;
        state.value.jumpUntil = 0;
        const loc = state.value.entries[target];
        await hold(() => h.restore(loc));
    }

    return {
        projectId, state, canBack, canForward,
        entries: computed(() => state.value.entries),
        index: computed(() => state.value.index),
        attach, record, recordJump, jump, follow, go,
        back: () => go(-1),
        forward: () => go(1),
    };
});
