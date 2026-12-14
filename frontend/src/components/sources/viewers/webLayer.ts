/**
 * The text layer of a web source's version (`GET …/content` without a selector answers it as `layer`,
 * with the version's fetch facts in `meta`), cached per source and version: versions are immutable.
 */
import type { SourcesApi } from "@/lib/sources/api";
import type { WebLayer } from "@/lib/sources/web";

export interface WebVersionText {
    layer: WebLayer;
    meta: Record<string, unknown>;
}

const CACHE_SIZE = 12;
const cache = new Map<string, Promise<WebVersionText>>();

export function loadWebLayer(api: SourcesApi, sourceId: string, key: string, version: string): Promise<WebVersionText> {
    const id = `${sourceId}\u0000${version}`;
    let hit = cache.get(id);
    if (!hit) {
        hit = api.content(key, version).then((c) => ({
            layer: c.layer ?? { title: "", format: null, blocks: [], sections: [] },
            meta: c.meta ?? {},
        }));
        hit.catch(() => cache.delete(id));
        cache.set(id, hit);
        if (cache.size > CACHE_SIZE) cache.delete(cache.keys().next().value!);
    }
    return hit;
}
