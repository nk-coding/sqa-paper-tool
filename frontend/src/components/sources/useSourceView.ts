/**
 * State of the source view `sources/:sourceKey?v=&sel=&diff=`: the source with its versions and the
 * evidence citing it, the version shown (`v`: 12 hex or `v3`; none = the head), the selection (`sel`)
 * and the version compared with (`diff`). The query is the state, so a link opens exactly this view.
 */
import { computed, ref, watch } from "vue";
import { useRoute, useRouter } from "vue-router";
import { errorText } from "@/lib/api";
import { sourceAddress } from "@/lib/sources/address";
import type { SourceDetail, SourceVersion } from "@/lib/sources/types";
import { sourceQuery, useSources, type SourceQuery } from "./context";

/** The version a `v` query names (12 hex prefix or `v<seq>`), else the head. */
export function versionNamed(versions: SourceVersion[], v: string | null | undefined): SourceVersion | null {
    const want = String(v ?? "").trim().toLowerCase();
    const head = versions.find((x) => x.head) ?? versions[0] ?? null;
    if (!want) return head;
    return versions.find((x) => x.version === want || `v${x.seq}` === want || (want.length >= 6 && x.version.startsWith(want))) ?? null;
}

/** The version before `version` (the default to compare with), or null for the first. */
export function previousVersion(versions: SourceVersion[], version: SourceVersion | null): SourceVersion | null {
    if (!version) return null;
    return [...versions].filter((x) => x.seq < version.seq).sort((a, b) => b.seq - a.seq)[0] ?? null;
}

export function useSourceView(key: () => string) {
    const route = useRoute();
    const router = useRouter();
    const { ctx, store } = useSources();
    const detail = ref<SourceDetail | null>(null);
    const error = ref<string | null>(null);
    const loading = ref(false);

    async function load(): Promise<void> {
        const api = ctx.api.value;
        if (!api) return;
        loading.value = true;
        try {
            const d = await api.get(key());
            detail.value = d;
            store.upsert(d);
            error.value = null;
        } catch (err) {
            detail.value = null;
            error.value = errorText(err);
        } finally {
            loading.value = false;
        }
    }
    watch([key, ctx.api], load, { immediate: true });

    const q = (name: string) => (typeof route.query[name] === "string" ? (route.query[name] as string) : "");
    const selector = computed(() => q("sel"));
    const shown = computed(() => (detail.value ? versionNamed(detail.value.versions, q("v")) : null));
    const isHead = computed(() => !!shown.value?.head);
    const compare = computed(() => {
        if (!detail.value || !route.query.diff) return null;
        return versionNamed(detail.value.versions, q("diff")) ?? previousVersion(detail.value.versions, shown.value);
    });
    /** Editors write a note on its head; its address then names no version (the head when attached). */
    const editableNote = computed(() => ctx.canEdit.value && detail.value?.kind === "note" && isHead.value);
    const address = computed(() => {
        const d = detail.value;
        if (!d || !shown.value || !selector.value) return null;
        return sourceAddress(d.key, editableNote.value ? null : shown.value.version, selector.value);
    });

    function setQuery(patch: SourceQuery): void {
        const next = { v: q("v"), sel: q("sel"), diff: q("diff"), ...patch };
        void router.replace({ query: sourceQuery(next) });
    }

    return { ctx, store, detail, error, loading, load, selector, shown, isHead, compare, editableNote, address, setQuery };
}
