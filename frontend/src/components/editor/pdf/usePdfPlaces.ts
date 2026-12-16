/**
 * Where every review item sits in the shown build's PDF, for the PDF layout's rail (ADR 5 §2):
 * the build's positions (exact, by anchor id) and its SyncTeX (the fallback, needs the file's text),
 * loaded only while the rail is in use (`enabled`), each time the shown build or its position build
 * changes. An answer that arrives after a newer request is dropped; a failed load places nothing by
 * that way, quietly (the item is then listed as not in the PDF).
 */
import { computed, shallowRef, watch, type Ref } from "vue";
import type { Anchor } from "@/lib/annotations/types";
import { placeOf, type PdfPlace } from "@/lib/annotations/pdfPlaces";
import { loadPositions, positionsEpoch, type BuildPositions } from "@/lib/positions/load";
import { loadSyncTex, type PdfSyncObject } from "@/lib/synctex";

export interface PlacedItems {
    threads: readonly { id: string; anchor: Anchor }[];
    claims: readonly { id: string; anchor: Anchor }[];
    suggestions: readonly { id: string; anchor: Anchor }[];
    liveRange(id: string): { from: number; to: number } | null;
}

const NONE: ReadonlyMap<string, PdfPlace> = new Map();

/** The latest answer of `load(url())` while `enabled`, else null. */
function latest<T>(enabled: () => boolean, url: () => string | null, load: (url: string) => Promise<T | null>) {
    const value = shallowRef<T | null>(null);
    let run = 0;
    watch([enabled, url], async () => {
        const mine = ++run;
        const at = enabled() ? url() : null;
        const next = at ? await load(at).catch(() => null) : null;
        if (mine === run) value.value = next;
    }, { immediate: true });
    return value;
}

export function usePdfPlaces(opts: {
    items: PlacedItems;
    positionsUrl: Ref<string | null>;
    synctexUrl: Ref<string | null>;
    textOf: (fileId: string) => string | null;
    /** Bumped when a fetched text arrives (textOf may answer now). */
    textsArrived: Ref<number>;
    enabled: () => boolean;
}): Ref<ReadonlyMap<string, PdfPlace>> {
    const positions = latest<BuildPositions>(opts.enabled, () => opts.positionsUrl.value, loadPositions);
    watch(positionsEpoch, () => {
        // A position build finished: the pending answer is asked again (loadPositions keeps only final ones).
        const url = opts.enabled() ? opts.positionsUrl.value : null;
        if (url) void loadPositions(url).then((p) => p && (positions.value = p), () => undefined);
    });
    const sync = latest<PdfSyncObject>(opts.enabled, () => opts.synctexUrl.value, loadSyncTex);

    return computed(() => {
        if (!opts.enabled()) return NONE;
        void opts.textsArrived.value;
        const src = { positions: positions.value, sync: sync.value, textOf: opts.textOf };
        const out = new Map<string, PdfPlace>();
        for (const list of [opts.items.threads, opts.items.claims, opts.items.suggestions]) {
            for (const it of list) {
                const place = placeOf(it.anchor, src, opts.items.liveRange(it.id));
                if (place) out.set(it.id, place);
            }
        }
        return out;
    });
}
