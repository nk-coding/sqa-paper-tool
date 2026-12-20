<script setup lang="ts">
/**
 * The Review panel's cards level with their passages (ADR 11 §2a): in *This file* beside the editor,
 * each card level with its line in the active file's editor; in the *PDF* layout, each level with where
 * its passage is typed in the PDF (margin/geometry.ts). The positions are measured on screen, so the
 * cards line up although the panel sits left of the editor. Overlapping cards stack downward with a
 * connector to their line; the focused card expands and sits on its line while the others make room.
 * A click on a card focuses it and brings its passage into view; a wheel over the cards scrolls the
 * editor or the PDF (past the end it moves the cards themselves). Only the cards within a screen of the
 * view are rendered, plus the focused one, the one being re-attached and a drop target
 * (lib/annotations/marginWindow.ts). A claim's card takes evidence dragged from the literature.
 */
import { computed, nextTick, ref, toRef, watch } from "vue";
import { useI18n } from "vue-i18n";
import { FileCode } from "@lucide/vue";
import { Button } from "@/components/ui/button";
import { reviewMargin } from "@/lib/annotations/margin";
import type { MarginEntry, MarginKind } from "@/lib/annotations/marginEntries";
import { layoutMargin, marginExtent, type MarginItem, type MarginPlacement } from "@/lib/annotations/marginLayout";
import { cardsInBand, marginBand, sameItems, samePlacements } from "@/lib/annotations/marginWindow";
import type { useClaimActions } from "../claimActions";
import { caretItem, hoveredItem } from "../editor/hover";
import { editorGeometry, usePdfGeometry, type MarginGeometry, type PdfRail } from "../margin/geometry";
import { entryHandlers } from "../margin/handlers";
import { heightKey, useCardHeights } from "../margin/useCardHeights";
import type { useEvidenceCardDrop } from "../margin/useEvidenceCardDrop";
import { useMarginGeometry } from "../margin/useMarginGeometry";
import ReattachForm from "../parts/ReattachForm.vue";
import type { useAnnotations } from "../useAnnotations";
import ReviewItemBody from "./ReviewItemBody.vue";

const props = defineProps<{
    /** The placed items (the pinned ones are listed above, as rows). */
    entries: readonly MarginEntry[];
    /** The editor's file; null with `pdf`. */
    fileId: string | null;
    /** The PDF to line up with (the *PDF* layout); an instance is one or the other for its whole life. */
    pdf: PdfRail | null;
    a: ReturnType<typeof useAnnotations>;
    claimActions: ReturnType<typeof useClaimActions>;
    drop: ReturnType<typeof useEvidenceCardDrop>;
}>();
const emit = defineEmits<{ open: [entry: MarginEntry] }>();
const { t } = useI18n();
const { ctx, store, busy, confirmReattach } = props.a;

const body = ref<HTMLElement | null>(null);
const pdf = props.pdf;
const posOf = (e: MarginEntry) => store.liveRange(e.key)?.from ?? e.item.anchor.start;
const geo: MarginGeometry = pdf
    ? usePdfGeometry(pdf, body)
    : editorGeometry(useMarginGeometry(ctx, toRef(props, "fileId"), body), posOf, () => store.placedIn(props.fileId));
const { heights, track } = useCardHeights();
const extra = ref(0);

const byKey = computed(() => new Map(props.entries.map((e) => [e.key, e])));
/** Expanded while focused, unless a draft is being written in the panel. */
const focusKey = computed(() => (store.draft && !store.draft.at ? null : (store.focus?.id ?? null)));

/** The items with their lines and heights (measured, else guessed); without a line yet, none. */
function marginItems(): MarginItem[] {
    const items: MarginItem[] = [];
    for (const e of props.entries) {
        const top = geo.topOf(e);
        const h = heights.get(heightKey(e.key, e.key === focusKey.value)) ?? heights.get(e.key) ?? 56;
        if (top != null) items.push({ id: e.key, anchor: top, height: h });
    }
    return items;
}

/** Memoised: an edit that moves no card (most keystrokes) returns the same layout, and nothing re-renders. */
let laidOut: { items: MarginItem[]; focus: string | null; placed: MarginPlacement[] } | null = null;
const layout = computed(() => {
    void geo.tick.value;
    const items = marginItems();
    const focus = focusKey.value;
    if (laidOut && laidOut.focus === focus && sameItems(laidOut.items, items)) return laidOut.placed;
    laidOut = { items, focus, placed: layoutMargin(items, { focus, gap: 8, minTop: 4 }) };
    return laidOut.placed;
});
/** Cards that must be in the DOM wherever they are. */
const kept = computed(() => new Set([focusKey.value, store.reattaching?.id, props.drop.over.value].filter((k): k is string => !!k)));
/** The rendered cards: those near the view (memoised, so scrolling within the band re-renders nothing). */
let shown: MarginPlacement[] = [];
const visible = computed(() => {
    const next = cardsInBand(layout.value, marginBand(geo.offset.value - extra.value, geo.height.value), kept.value);
    if (!samePlacements(next, shown)) shown = next;
    return shown;
});
const cards = computed(() => visible.value.flatMap((p) => {
    const entry = byKey.value.get(p.id);
    return entry ? [{ ...p, entry }] : [];
}));
const maxExtra = computed(() => Math.max(0, marginExtent(layout.value) + geo.offset.value - geo.height.value + 16));

watch(() => geo.atEnd.value, (end) => !end && (extra.value = 0));
watch(() => props.fileId, () => (extra.value = 0));

/** Focus from elsewhere (a PDF mark, the Claims area): beside the editor, its line comes into view. */
watch(focusKey, (key) => {
    const e = key && !pdf ? byKey.value.get(key) : null;
    if (e) geo.reveal(e);
});
/** A group picked in the filter with no card in view (the cards would look empty): go to its first card. */
watch(() => reviewMargin.group, async (group) => {
    if (!group) return;
    await nextTick();
    const view = marginBand(geo.offset.value - extra.value, geo.height.value, 0);
    if (layout.value.some((p) => p.top + p.height >= view.top && p.top <= view.bottom)) return;
    const first = geo.order([...props.entries])[0];
    if (first) emit("open", first);
});

function focusCard(e: MarginEntry) {
    if (store.focus?.id !== e.key) emit("open", e);
}

/** Wheel over the cards scrolls the editor or the PDF; past its end it moves the cards themselves. */
function onWheel(e: WheelEvent) {
    if (!geo.bound.value || (e.target as Element | null)?.closest("[data-margin-scroll]")) return;
    const dy = e.deltaMode === 1 ? e.deltaY * 16 : e.deltaMode === 2 ? e.deltaY * geo.pageHeight() : e.deltaY;
    e.preventDefault();
    if (dy > 0 && geo.atEnd.value && extra.value < maxExtra.value) extra.value = Math.min(maxExtra.value, extra.value + dy);
    else if (dy < 0 && extra.value > 0) extra.value = Math.max(0, extra.value + dy);
    else geo.scrollBy(dy);
}

const BAR: Record<MarginKind, string> = {
    thread: "border-l-accent-amber",
    claim: "border-l-accent-blue",
    suggestion: "border-l-house-in",
};
/** Connector from the line (left edge) to a card that had to move away from it. */
const connector = (anchor: number, top: number) => `0,${anchor + 9} 5,${anchor + 9} 5,${top + 12} 12,${top + 12}`;
const pathOf = (e: MarginEntry) => props.a.pathOf(e.item.anchor.file_id) || e.item.anchor.path || undefined;
</script>

<template>
    <div ref="body" class="relative min-h-0 flex-1 overflow-hidden" data-review-cards @wheel="onWheel" @scroll="body && (body.scrollTop = 0)" @click.self="store.clearFocus()">
        <div class="absolute inset-x-0 top-0" :style="{ transform: `translateY(${geo.offset.value - extra}px)` }">
            <svg class="pointer-events-none absolute top-0 left-0 h-px w-3 overflow-visible" aria-hidden="true">
                <template v-for="p in visible" :key="p.id">
                    <polyline v-if="p.displaced" :points="connector(p.anchor, p.top)" fill="none" stroke-width="1" :class="p.id === focusKey ? 'stroke-ring' : 'stroke-muted-foreground/40'" />
                </template>
            </svg>
            <article
                v-for="p in cards"
                :key="p.id"
                :ref="(el) => track(heightKey(p.id, p.id === focusKey), el)"
                :data-margin-card="p.id"
                :data-review-item="p.id"
                :data-expanded="p.id === focusKey || undefined"
                :data-hovered="p.id === hoveredItem || p.id === caretItem || undefined"
                class="margin-card absolute top-0 right-2 left-3 rounded-md border-l-2 bg-background p-2 text-xs shadow-xs ring-1 data-hovered:ring-ring [&_:is(input,textarea)]:cursor-text"
                :class="[BAR[p.entry.kind], p.id === focusKey ? 'z-10 shadow-sm ring-ring/60' : 'cursor-pointer ring-border/70', drop.over.value === p.id && 'ring-2 ring-primary']"
                :style="{ translate: `0 ${p.top}px` }"
                :data-evidence-drop="drop.over.value === p.id || undefined"
                @click="focusCard(p.entry)"
                @dragover="p.entry.kind === 'claim' && drop.dragover(p.entry.item, $event)"
                @dragleave="p.entry.kind === 'claim' && drop.dragleave(p.entry.item, $event)"
                @drop="p.entry.kind === 'claim' && drop.drop(p.entry.item, $event)"
            >
                <ReviewItemBody :entry="p.entry" :a="a" :claim-actions="claimActions" :on="entryHandlers(a, claimActions, p.entry)" :path="pdf ? pathOf(p.entry) : undefined" :expanded="p.id === focusKey" />
                <Button
                    v-if="pdf && p.id === focusKey"
                    variant="ghost"
                    size="xs"
                    class="mt-1.5 -ml-1 text-muted-foreground"
                    data-show-in-source
                    @click.stop="a.reveal(p.entry.kind, p.id, p.entry.item.anchor)"
                >
                    <FileCode />{{ t("annotations.margin.showInSource") }}
                </Button>
                <ReattachForm
                    v-if="store.reattaching?.id === p.id"
                    class="mt-2"
                    :target="store.reattaching"
                    :picked="store.picked"
                    :busy="busy === 'reattach'"
                    @confirm="confirmReattach"
                    @cancel="store.cancelReattach()"
                />
            </article>
        </div>
    </div>
</template>

<style scoped>
.margin-card {
    transition: translate var(--motion-anchored-in) var(--motion-arrive);
}
@media (prefers-reduced-motion: reduce) {
    .margin-card {
        transition: none;
    }
}
</style>
