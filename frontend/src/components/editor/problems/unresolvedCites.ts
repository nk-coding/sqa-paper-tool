/**
 * `\cite` keys that no .bib file of the project defines (GET /bib/unresolved), shown as warnings
 * in the Problems panel with where each key is cited and the quick fix (a project paper keeps the
 * cited key, or an identifier is registered and added). Unlike the build's own "citation
 * undefined" warnings they are there before the first build and name every site.
 *
 * Part of the editor session: loaded with the manuscript, again after every finished build (the
 * server builds after each change) and on `refs` / `papers` events.
 */
import { ref, watch, type Ref, type ShallowRef } from "vue";
import { errorText } from "@/lib/api";
import type { AnnotationsApi } from "@/lib/annotations/api";
import type { UnresolvedKey } from "@/lib/annotations/types";
import type { Build } from "@/lib/writing/types";

export interface CiteSources {
    api: AnnotationsApi;
    manuscript: Ref<boolean>;
    lastBuild: ShallowRef<Build | null>;
    onEvent: (type: string, fn: () => void) => void;
}

export function useUnresolvedCites({ api, manuscript, lastBuild, onEvent }: CiteSources) {
    const list = ref<UnresolvedKey[]>([]);
    /** The key whose fix is running. */
    const busy = ref<string | null>(null);
    const notice = ref<string | null>(null);
    let loading: Promise<void> | null = null;
    let again = false;

    async function fetchOnce(): Promise<void> {
        try {
            list.value = await api.refs.unresolved();
        } catch {
            // a failed refresh keeps the last list; the next build or event loads again
        }
    }

    /** Load now, or once more right after the load in flight (no parallel requests). */
    function load(): Promise<void> {
        if (!manuscript.value) {
            list.value = [];
            return Promise.resolve();
        }
        if (loading) {
            again = true;
            return loading;
        }
        loading = fetchOnce().finally(() => {
            loading = null;
            if (again) {
                again = false;
                void load();
            }
        });
        return loading;
    }

    async function fix(key: string, body: { paper_id?: string; identifier?: string }): Promise<void> {
        busy.value = key;
        notice.value = null;
        try {
            await api.refs.add({ ...body, key });
            await load();
        } catch (err) {
            notice.value = errorText(err);
        } finally {
            if (busy.value === key) busy.value = null;
        }
    }

    function listen(): void {
        for (const type of ["refs", "papers"]) onEvent(type, () => void load());
        watch(() => (lastBuild.value?.status === "running" ? null : lastBuild.value?.number), (n) => n != null && void load());
        watch(manuscript, () => void load(), { immediate: true });
    }

    return {
        list, busy, notice, load, listen,
        addPaper: (key: string, paperId: string) => fix(key, { paper_id: paperId }),
        register: (key: string, identifier: string) => fix(key, { identifier }),
    };
}

export type UnresolvedCites = ReturnType<typeof useUnresolvedCites>;
