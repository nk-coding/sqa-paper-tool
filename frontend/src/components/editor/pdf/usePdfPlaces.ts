/**
 * Where every review item sits in the shown build's PDF, for the PDF layout's rail (ADR 5 §2), and
 * its faint mark there (§6.1): the build's positions (exact, by anchor id) and its SyncTeX (the
 * fallback, needs the file's text), loaded only while the rail is in use (`enabled`), each time the
 * shown build or its position build changes. An answer that arrives after a newer request is dropped;
 * a failed load places nothing by that way, quietly (the item is then listed as not in the PDF).
 */
import { computed, shallowRef, watch, type Ref, type ShallowRef } from "vue";
import type { ItemMark } from "@/components/pdf/mark";
import type { AnnotKind } from "@/lib/annotations/ranges";
import type { Anchor } from "@/lib/annotations/types";
import { placeOf, type PdfPlace } from "@/lib/annotations/pdfPlaces";
import { loadPositions, positionsEpoch, type BuildPositions } from "@/lib/positions/load";
import { loadSyncTex, type PdfSyncObject } from "@/lib/synctex";
import { itemMarkOf } from "./reviewMark";
import type { MacroTexts } from "./selectionSource";

export interface PlacedItems {
    threads: readonly { id: string; anchor: Anchor }[];
    claims: readonly { id: string; anchor: Anchor }[];
    suggestions: readonly { id: string; anchor: Anchor }[];
    liveRange(id: string): { from: number; to: number } | null;
}

/** The shown build's positions and SyncTeX, while the rail is in use. */
export interface PdfSources {
    positions: ShallowRef<BuildPositions | null>;
    sync: ShallowRef<PdfSyncObject | null>;
}

/** What placing an item needs besides the sources: its file's text, and when more texts are known. */
interface TextsAndSwitch {
    sources: PdfSources;
    textOf: (fileId: string) => string | null;
    /** Bumped when a fetched text arrives (textOf may answer now). */
    textsArrived: Ref<number>;
    enabled: () => boolean;
}

const NONE: ReadonlyMap<string, PdfPlace> = new Map();
const NO_MARKS: readonly ItemMark[] = [];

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

export function usePdfSources(opts: { positionsUrl: Ref<string | null>; synctexUrl: Ref<string | null>; enabled: () => boolean }): PdfSources {
    const positions = latest<BuildPositions>(opts.enabled, () => opts.positionsUrl.value, loadPositions);
    watch(positionsEpoch, () => {
        // A position build finished: the pending answer is asked again (loadPositions keeps only final ones).
        const url = opts.enabled() ? opts.positionsUrl.value : null;
        if (url) void loadPositions(url).then((p) => p && (positions.value = p), () => undefined);
    });
    return { positions, sync: latest<PdfSyncObject>(opts.enabled, () => opts.synctexUrl.value, loadSyncTex) };
}

export function usePdfPlaces(opts: TextsAndSwitch & { items: PlacedItems }): Ref<ReadonlyMap<string, PdfPlace>> {
    return computed(() => {
        if (!opts.enabled()) return NONE;
        void opts.textsArrived.value;
        const src = { positions: opts.sources.positions.value, sync: opts.sources.sync.value, textOf: opts.textOf };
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

/** The faint marks of the `listed` items (the rail's cards), while enabled. */
export function useItemMarks(opts: TextsAndSwitch & {
    listed: () => readonly { key: string; kind: AnnotKind; item: { anchor: Anchor } }[];
    liveRange(id: string): { from: number; to: number } | null;
    /** What the project's macros print. */
    macros?: () => MacroTexts;
}): Ref<readonly ItemMark[]> {
    return computed(() => {
        if (!opts.enabled()) return NO_MARKS;
        void opts.textsArrived.value;
        const src = { positions: opts.sources.positions.value, sync: opts.sources.sync.value, textOf: opts.textOf, macros: opts.macros?.() };
        if (!src.sync) return NO_MARKS;
        return opts.listed().flatMap((e) => itemMarkOf({ id: e.key, kind: e.kind, anchor: e.item.anchor }, opts.liveRange(e.key), src) ?? []);
    });
}
