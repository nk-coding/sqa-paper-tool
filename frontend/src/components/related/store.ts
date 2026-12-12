/**
 * The open project's papers, shared by the side-panel list (RelatedSidebar), the
 * Related work overview, the reader and the chat (`#` mentions). Refetches on the
 * project's `papers` event (the worker resolved a paper's metadata) and polls while
 * a paper is being analysed or waits for its metadata, so titles and state pills
 * move on by themselves.
 */
import { defineStore } from "pinia";
import { computed, ref } from "vue";
import { errorText } from "@/lib/api";
import { relatedState, type RelatedApi } from "@/lib/relatedApi";
import type { ProjectPaper, RelatedState } from "@/types";

const POLL_MS = 5000;
/** Faster while a just-registered paper waits for its title (the worker's metadata lookup). */
const PENDING_POLL_MS = 2000;
/** How long a registered paper without a title counts as "metadata pending". */
const PENDING_FOR_MS = 120_000;

/** Registered by identifier a moment ago and still without a title: the lookup is running. */
export function metadataPending(p: ProjectPaper, now = Date.now()): boolean {
    if (p.title || p.state !== "registered" || !(p.doi || p.arxiv_id) || !p.added_at) return false;
    return now - Date.parse(p.added_at) < PENDING_FOR_MS;
}

/** Milliseconds until the next poll, or null when nothing is moving. */
export function pollDelay(papers: ProjectPaper[], now = Date.now()): number | null {
    if (papers.some((p) => metadataPending(p, now))) return PENDING_POLL_MS;
    return papers.some((p) => relatedState(p.state) === "processing") ? POLL_MS : null;
}

export const useRelatedStore = defineStore("related", () => {
    const projectId = ref<string | null>(null);
    const papers = ref<ProjectPaper[]>([]);
    const loading = ref(false);
    const error = ref<string | null>(null);
    let api: RelatedApi | null = null;
    let timer: number | undefined;
    let loadedAt = 0;

    const counts = computed(() => {
        const c: Record<RelatedState, number> = { ready: 0, processing: 0, missing: 0, failed: 0 };
        for (const p of papers.value) c[relatedState(p.state)]++;
        return c;
    });

    /** Switch to `id` (clears the list when the project changes) and load it. */
    async function use(id: string, client: RelatedApi): Promise<void> {
        const fresh = projectId.value === id && Date.now() - loadedAt < 2000;
        if (projectId.value !== id) {
            projectId.value = id;
            papers.value = [];
        }
        api = client;
        if (!fresh) await refresh();
    }

    async function refresh(): Promise<void> {
        if (!api) return;
        const forProject = projectId.value;
        loading.value = true;
        loadedAt = Date.now();
        try {
            const list = await api.list();
            if (forProject !== projectId.value) return;
            papers.value = list;
            error.value = null;
        } catch (err) {
            error.value = errorText(err);
        } finally {
            loading.value = false;
        }
        schedule();
    }

    function schedule(): void {
        window.clearTimeout(timer);
        const delay = pollDelay(papers.value);
        if (delay !== null) timer = window.setTimeout(refresh, delay);
    }

    /** Refetch on the `papers` events of `source` (one event stream, e.g. the shell's session, at a time). */
    let following: { source: object; off: () => void } | null = null;
    function follow(source: object, subscribe: (fn: () => void) => () => void): void {
        if (following?.source === source) return;
        following?.off();
        following = { source, off: subscribe(() => void refresh()) };
    }

    /** Put a changed / added paper into the list without a reload. */
    function upsert(p: ProjectPaper): void {
        const i = papers.value.findIndex((x) => x.id === p.id);
        papers.value = i < 0 ? [p, ...papers.value] : papers.value.map((x) => (x.id === p.id ? { ...x, ...p } : x));
        schedule();
    }

    function drop(paperId: string): void {
        papers.value = papers.value.filter((p) => p.id !== paperId);
    }

    function byId(paperId: string): ProjectPaper | null {
        return papers.value.find((p) => p.id === paperId) ?? null;
    }

    return { projectId, papers, loading, error, counts, use, refresh, follow, upsert, drop, byId };
});
