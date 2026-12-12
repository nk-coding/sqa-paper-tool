import { watch } from "vue";
import { useProjectShell } from "@/components/layout/projectShell";
import { useRelated, type RelatedContext } from "./context";
import { useRelatedStore } from "./store";

/**
 * The related-work context plus the project's paper list, loaded for the current project and
 * kept current by the project's `papers` events (inside the shell).
 */
export function useRelatedPapers(): { ctx: RelatedContext; store: ReturnType<typeof useRelatedStore> } {
    const ctx = useRelated();
    const store = useRelatedStore();
    const shell = useProjectShell();
    watch(ctx.api, (api) => {
        const id = ctx.projectId.value;
        if (!api || !id) return;
        void store.use(id, api);
        const session = shell?.session.value;
        if (session) store.follow(session, (fn) => session.ctx.onEvent("papers", fn));
    }, { immediate: true });
    return { ctx, store };
}
