/**
 * The whole text of one version of a source (versions are immutable, so it is cached per source
 * and version; a few at a time). Line numbers are the server's: the content route answers the
 * normalised lines every selector counts.
 */
import { ref, watch, type Ref } from "vue";
import { errorText } from "@/lib/api";
import type { SourcesApi } from "@/lib/sources/api";

const CACHE_SIZE = 24;
const cache = new Map<string, Promise<string>>();

function cached(id: string, load: () => Promise<string>): Promise<string> {
    let hit = cache.get(id);
    if (!hit) {
        hit = load();
        hit.catch(() => cache.delete(id));
        cache.set(id, hit);
        if (cache.size > CACHE_SIZE) cache.delete(cache.keys().next().value!);
    }
    return hit;
}

/** Text of `version` of `key` (the content route; `raw`: the exact bytes, e.g. a note to edit). */
export function loadSourceText(api: SourcesApi, sourceId: string, key: string, version: string, raw = false): Promise<string> {
    const id = `${sourceId}\u0000${key}\u0000${version}\u0000${raw ? "raw" : "lines"}`;
    return cached(id, () => (raw ? api.raw(key, version) : api.content(key, version).then((c) => c.text)));
}

/** Reactive text of a version: `text` null while loading, `error` when it failed. */
export function useSourceText(source: () => { api: SourcesApi; sourceId: string; key: string; version: string; raw?: boolean } | null) {
    const text: Ref<string | null> = ref(null);
    const error = ref<string | null>(null);
    watch(source, async (s, _old, onCleanup) => {
        let stale = false;
        onCleanup(() => (stale = true));
        text.value = null;
        error.value = null;
        if (!s) return;
        try {
            const value = await loadSourceText(s.api, s.sourceId, s.key, s.version, s.raw);
            if (!stale) text.value = value;
        } catch (err) {
            if (!stale) error.value = errorText(err);
        }
    }, { immediate: true, deep: true });
    return { text, error };
}
