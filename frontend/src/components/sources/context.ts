/**
 * What the source views need from the project shell (components/layout/projectShell.ts): the API
 * client with the guest's share auth, the role, links inside the project and the project's source
 * list (loaded once per project, kept current by the project's `claims` events).
 */
import { computed, watch, type ComputedRef } from "vue";
import type { RouteLocationRaw } from "vue-router";
import { useProjectShell } from "@/components/layout/projectShell";
import { sourcesApi, type SourcesApi } from "@/lib/sources/api";
import { useSourcesStore } from "./store";

export interface SourcesContext {
    projectId: ComputedRef<string | null>;
    api: ComputedRef<SourcesApi | null>;
    /** Editor role: add, upload, write notes, remove, flip the confidential flag. */
    canEdit: ComputedRef<boolean>;
    guest: boolean;
    /** The project has a manuscript (claims, the editor, project files). */
    manuscript: ComputedRef<boolean>;
    /** The source view: `/sources/:sourceKey?v=&sel=` (no key: the overview). */
    to(key?: string | null, query?: SourceQuery): RouteLocationRaw;
}

export interface SourceQuery {
    v?: string | null;
    sel?: string | null;
    diff?: string | null;
}

/** The query of a source link, without empty entries. */
export function sourceQuery(q: SourceQuery = {}): Record<string, string> {
    return Object.fromEntries(Object.entries(q).filter((e): e is [string, string] => !!e[1]));
}

export function useSourcesContext(): SourcesContext {
    const shell = useProjectShell();
    const projectId = computed(() => shell?.projectId.value ?? null);
    const api = computed(() => {
        const id = projectId.value;
        if (!id) return null;
        return sourcesApi(id, shell?.shareToken ? { shareToken: shell.shareToken, guestName: shell.guestName.value } : null);
    });
    return {
        projectId,
        api,
        canEdit: computed(() => !!shell?.canEdit.value && !shell?.guest),
        guest: shell?.guest ?? false,
        manuscript: computed(() => shell?.manuscript.value ?? false),
        to: (key, query = {}) => {
            if (!shell) return { path: `/p/${projectId.value}/sources${key ? `/${encodeURIComponent(key)}` : ""}`, query: sourceQuery(query) };
            return key ? shell.to("source", { sourceKey: key }, sourceQuery(query)) : shell.to("sources", {}, sourceQuery(query));
        },
    };
}

/** The context plus the project's source list, loaded for the current project. */
export function useSources(): { ctx: SourcesContext; store: ReturnType<typeof useSourcesStore> } {
    const ctx = useSourcesContext();
    const store = useSourcesStore();
    const shell = useProjectShell();
    watch(ctx.api, (api) => {
        const id = ctx.projectId.value;
        if (!api || !id || store.projectId === id && store.sources.length) return;
        void store.use(id, api);
        const session = shell?.session.value;
        if (session) store.follow((fn) => session.ctx.onEvent("claims", fn));
    }, { immediate: true });
    // The role arrives with the project row, often after the API client: ask for the kinds (Add link)
    // once the caller turns out to be an editor, not only if they already were.
    watch(ctx.canEdit, (can) => can && void store.loadKinds(), { immediate: true });
    return { ctx, store };
}
