/**
 * The open project's sources, shared by the Sources panel, the source view, the evidence picker and
 * Verify. Reloaded after every write here and (debounced) on the project's `claims` event, since the
 * citation counts behind the *changed* / *lost* pills move with the claims.
 */
import { defineStore } from "pinia";
import { ref } from "vue";
import { errorText } from "@/lib/api";
import { sourceKinds, type SourcesApi } from "@/lib/sources/api";
import type { SourceBrief } from "@/lib/sources/types";

const EVENT_DEBOUNCE_MS = 800;
let kindsLoading: Promise<string[]> | null = null;

export const useSourcesStore = defineStore("sources", () => {
    const projectId = ref<string | null>(null);
    const sources = ref<SourceBrief[]>([]);
    const loading = ref(false);
    const error = ref<string | null>(null);
    /** The kinds the server resolves (null until known; guests never ask). */
    const kinds = ref<string[] | null>(null);
    let api: SourcesApi | null = null;
    let timer: number | undefined;
    let follows: (() => void) | null = null;

    async function use(id: string, client: SourcesApi): Promise<void> {
        if (projectId.value !== id) {
            projectId.value = id;
            sources.value = [];
        }
        api = client;
        await refresh();
    }

    async function refresh(): Promise<void> {
        if (!api) return;
        const forProject = projectId.value;
        loading.value = true;
        try {
            const list = await api.list();
            if (forProject !== projectId.value) return;
            sources.value = list;
            error.value = null;
        } catch (err) {
            error.value = errorText(err);
        } finally {
            loading.value = false;
        }
    }

    /** Refresh on the project's claim events (one listener per project). */
    function follow(subscribe: (fn: () => void) => () => void): void {
        follows?.();
        follows = subscribe(() => {
            window.clearTimeout(timer);
            timer = window.setTimeout(refresh, EVENT_DEBOUNCE_MS);
        });
    }

    async function loadKinds(): Promise<void> {
        if (kinds.value) return;
        kindsLoading ??= sourceKinds().catch(() => {
            kindsLoading = null;
            return [];
        });
        kinds.value = await kindsLoading;
    }

    function upsert(row: SourceBrief): void {
        const at = sources.value.findIndex((s) => s.id === row.id);
        if (at >= 0) sources.value.splice(at, 1, { ...sources.value[at], ...row });
        else sources.value.unshift(row);
    }

    function drop(key: string): void {
        sources.value = sources.value.filter((s) => s.key !== key);
    }

    const byKey = (key: string | null | undefined) => sources.value.find((s) => s.key === key || s.id === key) ?? null;

    return { projectId, sources, loading, error, kinds, use, refresh, follow, loadKinds, upsert, drop, byKey };
});
