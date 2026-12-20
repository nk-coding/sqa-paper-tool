<script setup lang="ts">
import { computed, nextTick, ref, toRef, watch } from "vue";
import { useI18n } from "vue-i18n";
import { FileCode } from "@lucide/vue";
import { Button } from "@/components/ui/button";
import { countsFor, documentCounts, reviewMargin } from "@/lib/annotations/margin";
import { documentEntries, marginEntries, type MarginEntry, type MarginKind } from "@/lib/annotations/marginEntries";
import { layoutMargin, marginExtent, type MarginItem, type MarginPlacement } from "@/lib/annotations/marginLayout";
import { cardsInBand, marginBand, sameItems, samePlacements } from "@/lib/annotations/marginWindow";
import { navPosition, stepEntry } from "@/lib/annotations/marginNav";
import { useAuthStore } from "@/stores/auth";
import { useClaimActions } from "./claimActions";
import { caretItem, hoveredItem } from "./editor/hover";
import DraftCard from "./margin/DraftCard.vue";
import { suggestionHandlers, threadHandlers, groupOf } from "./margin/handlers";
import MarginFilterBar from "./margin/MarginFilterBar.vue";
import MarginGroupFilter from "./margin/MarginGroupFilter.vue";
import { useValidationGroups } from "@/components/verify/groups/useValidationGroups";
import ReviewAllMenu from "@/components/editor/trackChanges/ReviewAllMenu.vue";
import OrphanedSection from "./margin/OrphanedSection.vue";
import SuggestionCard from "./margin/SuggestionCard.vue";
import ThreadCard from "./margin/ThreadCard.vue";
import { heightKey, useCardHeights } from "./margin/useCardHeights";
import { useEvidenceCardDrop } from "./margin/useEvidenceCardDrop";
import { editorGeometry, usePdfGeometry, type MarginGeometry, type PdfRail } from "./margin/geometry";
import { useMarginGeometry } from "./margin/useMarginGeometry";
import ClaimRow from "./parts/ClaimRow.vue";
import ReattachForm from "./parts/ReattachForm.vue";
import { useAnnotations } from "./useAnnotations";

/**
 * The review margin (Overleaf-style): a column beside the editor of `fileId` with one card per
 * comment thread, claim and pending suggestion, each level with the line of its anchor and
 * scrolling with the editor. Overlapping cards stack downward with a connector to their line;
 * the focused card expands and sits on its line while the others make room. Clicking a card
 * focuses it (and its highlight); Ctrl/Cmd+clicking a highlight (or its gutter dot) focuses the
 * card, hovering it or putting the caret into it marks the card (editor/hover.ts). The selection menu's drafts open as a card at the selection's line. Orphaned items are pinned at the top. A paper item
 * dragged from the literature onto a claim card joins its evidence. Under the header the validation-group
 * filter (one menu with progress and sign-off) narrows the claims to one group: the header's counts
 * follow it, and when none of the group's cards is in view the editor goes to the first one.
 * Every item is laid out, but only the cards within a screen of the view are rendered (plus the
 * focused one, the draft and the one being re-attached; lib/annotations/marginWindow.ts).
 * Mounted beside the editor by the shell in a column of ~280–320 px (it fills its parent);
 * renders nothing while `reviewMargin.open` is false.
 *
 * With `pdf` (the PDF layout, ADR 5) it is the rail beside the PDF instead: every item of the
 * document, each level with where its passage is typed (margin/geometry.ts); items the PDF does not
 * show are pinned at the top ("not in the PDF"), and clicking one opens its source beside the PDF.
 * The focused card offers *Show in source* (its file opens beside the PDF at the passage). A draft
 * made from a PDF selection opens there, level with the selection (`pdf.draftPlace`); no review-all
 * menu (it is per file).
 */
const props = defineProps<{ fileId: string | null; pdf?: PdfRail | null }>();
const { t } = useI18n();
const a = useAnnotations();
const { ctx, store, rights, notice, busy, confirmReattach } = a;
const claimActions = useClaimActions(a);
const cardDrop = useEvidenceCardDrop(a, claimActions);
const auth = useAuthStore();
const vg = useValidationGroups(a);
reviewMargin.bind(ctx.projectId);

const DRAFT = "draft";
const pdf = props.pdf ?? null; // an instance is one or the other for its whole life
const body = ref<HTMLElement | null>(null);
const posOf = (e: MarginEntry) => store.liveRange(e.key)?.from ?? e.item.anchor.start;
const editorGeo = pdf ? null : useMarginGeometry(ctx, toRef(props, "fileId"), body);
const geo: MarginGeometry = editorGeo
    ? editorGeometry(editorGeo, posOf, () => store.placedIn(props.fileId))
    : usePdfGeometry(pdf!, body);
const { heights, track } = useCardHeights();
const extra = ref(0);

const meId = computed(() => (ctx.shareToken ? null : (auth.me?.id ?? null)));
const listed = computed(() => (pdf
    ? documentEntries(store, reviewMargin.filter, reviewMargin.showResolved, reviewMargin.group)
    : marginEntries(store, props.fileId, reviewMargin.filter, reviewMargin.showResolved, reviewMargin.group)));
/** In the PDF: the items it shows are placed, the others are pinned with the orphaned ones. */
const entries = computed(() => {
    const { placed, orphaned } = listed.value;
    if (!pdf) return { placed, pinned: orphaned };
    const shows = (e: MarginEntry) => pdf.places.value.has(e.key);
    return { placed: placed.filter(shows), pinned: [...orphaned, ...placed.filter((e) => !shows(e))] };
});
const byKey = computed(() => new Map(entries.value.placed.map((e) => [e.key, e])));
const counts = computed(() => (pdf ? documentCounts(store, reviewMargin.group) : countsFor(store, props.fileId, reviewMargin.group)));
const resolved = computed(() => store.threads.filter((th) => th.resolved_at && (pdf ? !!th.anchor.file_id : th.anchor.file_id === props.fileId)).length);
/** The draft card: beside the editor, the draft of its file; beside the PDF, one made from a PDF selection. */
const draft = computed(() => {
    if (pdf) return pdf.draftPlace?.value ? store.draft : null;
    return store.draft && store.draft.range.file_id === props.fileId ? store.draft : null;
});
const orphans = computed(() => entries.value.pinned.map((e) => ({ key: e.key, kind: e.kind, anchor: e.item.anchor, path: pdf ? a.pathOf(e.item.anchor.file_id) || e.item.anchor.path : null })));

/** The listed items in reading order, for previous / next. */
const ordered = computed(() => {
    void geo.tick.value; // live positions move with edits
    return geo.order(entries.value.placed);
});
const position = computed(() => navPosition(ordered.value, store.focus?.id ?? null));
const focusKey = computed(() => (draft.value ? DRAFT : (store.focus?.id ?? null)));

/** The items with their lines and heights (measured, else guessed). */
function marginItems(): MarginItem[] {
    const items: MarginItem[] = [];
    const add = (id: string, top: number | null, guess: number) => {
        const h = heights.get(heightKey(id, id === focusKey.value)) ?? heights.get(id) ?? guess;
        if (top != null) items.push({ id, anchor: top, height: h });
    };
    // Until the editor has placed them against its synced text, the cards have no line yet (topOf: null).
    for (const e of entries.value.placed) add(e.key, geo.topOf(e), 56);
    if (draft.value) add(DRAFT, geo.draftTop(draft.value.range.start), 140);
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
const kept = computed(() => new Set([focusKey.value, DRAFT, store.reattaching?.id, cardDrop.over.value].filter((k): k is string => !!k)));
/** The rendered cards: those near the view (memoised, so scrolling within the band re-renders nothing). */
let shown: MarginPlacement[] = [];
const visible = computed(() => {
    const next = cardsInBand(layout.value, marginBand(geo.offset.value - extra.value, geo.height.value), kept.value);
    if (!samePlacements(next, shown)) shown = next;
    return shown;
});
const cards = computed(() => visible.value.map((p) => ({ ...p, entry: byKey.value.get(p.id) ?? null })));
const placedKeys = computed(() => new Set(layout.value.map((p) => p.id)));
/** Re-attaching something that has no card here (orphaned, or from another view): pinned on top. */
const reattachPinned = computed(() => !!store.reattaching && !placedKeys.value.has(store.reattaching.id));
const maxExtra = computed(() => Math.max(0, marginExtent(layout.value) + geo.offset.value - geo.height.value + 16));
const empty = computed(() => !entries.value.placed.length && !orphans.value.length && !draft.value);

watch(() => geo.atEnd.value, (end) => !end && (extra.value = 0));
watch(() => props.fileId, () => (extra.value = 0));

/** A highlight was clicked: make sure its card is not filtered away. */
watch(() => store.focus, (f) => {
    if (f && reviewMargin.group && !byKey.value.has(f.id)) reviewMargin.group = null;
    if (f) reviewMargin.reveal(f.kind);
});
/** A group that is gone (deleted elsewhere) filters nothing. */
watch(() => vg.store.groups, (list) => {
    if (reviewMargin.group && !list.some((g) => g.id === reviewMargin.group)) reviewMargin.group = null;
});

/** A group picked in the filter with no card in view (the margin would look empty): go to its first card. */
watch(() => reviewMargin.group, async (group) => {
    if (!group) return;
    await nextTick();
    const view = marginBand(geo.offset.value - extra.value, geo.height.value, 0);
    if (layout.value.some((p) => p.top + p.height >= view.top && p.top <= view.bottom)) return;
    const first = ordered.value[0];
    if (first) geo.reveal(first);
});

/** A new draft card: put the cursor into its first field without scrolling anything. */
watch(draft, async (d) => {
    if (!d) return;
    await nextTick();
    body.value?.querySelector<HTMLElement>(`[data-margin-card="${DRAFT}"] textarea, [data-margin-card="${DRAFT}"] input`)?.focus({ preventScroll: true });
});

function focusCard(key: string) {
    const e = byKey.value.get(key);
    if (!e || store.focus?.id === key) return;
    store.focusItem(e.kind, key, false);
    geo.reveal(e);
}

/** Previous / next item: selected like a click, the editor brought to its text. */
function step(d: 1 | -1) {
    const e = stepEntry(ordered.value, store.focus?.id ?? null, d);
    if (!e) return;
    store.focusItem(e.kind, e.key, false);
    geo.reveal(e);
}

/** A pinned item: focused here; in the PDF, shown in its source beside the PDF (it has no place here). */
function focusOrphan(key: string) {
    const e = entries.value.pinned.find((x) => x.key === key);
    if (e && pdf) a.reveal(e.kind, key, e.item.anchor);
    else if (e) store.focusItem(e.kind, key, false);
}

function reattachOrphan(key: string) {
    const e = entries.value.pinned.find((x) => x.key === key);
    if (e) a.anchorFixes(e.kind, e.key, e.item.anchor).reattach();
}

/** Wheel over the margin scrolls the editor; past the editor's end it moves the cards themselves. */
function onWheel(e: WheelEvent) {
    if (!geo.bound.value || (e.target as Element | null)?.closest("[data-margin-scroll]")) return;
    const dy = e.deltaMode === 1 ? e.deltaY * 16 : e.deltaMode === 2 ? e.deltaY * geo.pageHeight() : e.deltaY;
    e.preventDefault();
    if (dy > 0 && geo.atEnd.value && extra.value < maxExtra.value) extra.value = Math.min(maxExtra.value, extra.value + dy);
    else if (dy < 0 && extra.value > 0) extra.value = Math.max(0, extra.value + dy);
    else geo.scrollBy(dy);
}

const canFix = (kind: MarginKind) => (kind === "thread" ? rights.value.comment : rights.value.edit);
const BAR: Record<MarginKind | "draft", string> = {
    thread: "border-l-accent-amber",
    claim: "border-l-accent-blue",
    suggestion: "border-l-house-in",
    draft: "border-l-ring",
};
const kindOf = (key: string): MarginKind | "draft" => (key === DRAFT ? "draft" : (byKey.value.get(key)?.kind ?? "thread"));
/** Connector from the line (left edge) to a card that had to move away from it. */
const connector = (anchor: number, top: number) => `0,${anchor + 9} 5,${anchor + 9} 5,${top + 12} 12,${top + 12}`;
</script>

<template>
    <aside v-show="reviewMargin.open" data-review-margin class="flex min-h-0 w-full min-w-0 flex-1 flex-col overflow-hidden" :aria-label="t('annotations.margin.title')">
        <MarginFilterBar :counts="counts" :resolved="resolved" :position="position" @step="step">
            <ReviewAllMenu v-if="rights.decide && !pdf" :file-id="fileId" />
        </MarginFilterBar>
        <MarginGroupFilter :groups="vg.store.groups" />
        <p v-if="notice || store.error" class="shrink-0 px-2 py-1 text-xs text-destructive">{{ notice || store.error }}</p>
        <OrphanedSection :items="orphans" :can-fix="canFix" :not-in-pdf="!!pdf" @focus="focusOrphan" @reattach="reattachOrphan" />
        <div v-if="reattachPinned && store.reattaching" class="shrink-0 border-b border-border p-2">
            <ReattachForm :target="store.reattaching" :picked="store.picked" :busy="busy === 'reattach'" @confirm="confirmReattach" @cancel="store.cancelReattach()" />
        </div>
        <div ref="body" class="relative min-h-0 flex-1 overflow-hidden" @wheel="onWheel" @scroll="body && (body.scrollTop = 0)" @click.self="store.clearFocus()">
            <p v-if="!fileId && !pdf" class="p-4 text-xs text-muted-foreground">{{ t("annotations.margin.noFile") }}</p>
            <p v-else-if="empty" class="p-4 text-xs text-muted-foreground">{{ rights.comment ? t("annotations.margin.emptyHint") : t("annotations.margin.empty") }}</p>
            <div class="absolute inset-x-0 top-0" :style="{ transform: `translateY(${geo.offset.value - extra}px)` }">
                <svg class="pointer-events-none absolute top-0 left-0 h-px w-3 overflow-visible" aria-hidden="true">
                    <template v-for="p in visible" :key="p.id">
                        <polyline
                            v-if="p.displaced"
                            :points="connector(p.anchor, p.top)"
                            fill="none"
                            stroke-width="1"
                            :class="p.id === focusKey ? 'stroke-ring' : 'stroke-muted-foreground/40'"
                        />
                    </template>
                </svg>
                <article
                    v-for="p in cards"
                    :key="p.id"
                    :ref="(el) => track(heightKey(p.id, p.id === focusKey), el)"
                    :data-margin-card="p.id"
                    :data-focused="p.id === focusKey || undefined"
                    :data-hovered="p.id === hoveredItem || p.id === caretItem || undefined"
                    class="margin-card absolute top-0 right-2 left-3 rounded-md border-l-2 bg-background p-2 text-xs shadow-xs ring-1 data-hovered:ring-ring [&_:is(input,textarea)]:cursor-text"
                    :class="[BAR[kindOf(p.id)], p.id === focusKey ? 'z-10 shadow-sm ring-ring/60' : 'cursor-pointer ring-border/70', cardDrop.over.value === p.id && 'ring-2 ring-primary']"
                    :style="{ translate: `0 ${p.top}px` }"
                    :data-evidence-drop="cardDrop.over.value === p.id || undefined"
                    @click="focusCard(p.id)"
                    @dragover="p.entry?.kind === 'claim' && cardDrop.dragover(p.entry.item, $event)"
                    @dragleave="p.entry?.kind === 'claim' && cardDrop.dragleave(p.entry.item, $event)"
                    @drop="p.entry?.kind === 'claim' && cardDrop.drop(p.entry.item, $event)"
                >
                    <DraftCard v-if="p.id === DRAFT && draft" :draft="draft" :a="a" />
                    <template v-else-if="p.entry">
                        <ThreadCard
                            v-if="p.entry.kind === 'thread'"
                            :thread="p.entry.item"
                            :expanded="p.id === focusKey"
                            :can-comment="rights.comment"
                            :me-id="meId"
                            :busy="busy === p.id"
                            v-on="threadHandlers(a, p.entry.item)"
                        />
                        <ClaimRow
                            v-else-if="p.entry.kind === 'claim'"
                            card
                            :claim="p.entry.item"
                            :expanded="p.id === focusKey"
                            :active="p.id === focusKey"
                            :can-edit="rights.claim"
                            :can-pick="!ctx.shareToken"
                            :busy="busy === p.id"
                            :candidates="claimActions.candidates.get(p.id) ?? null"
                            :manual-check="claimActions.checks.get(p.id) ?? null"
                            v-on="claimActions.handlers(p.entry.item)"
                        />
                        <SuggestionCard
                            v-else
                            :suggestion="p.entry.item"
                            :expanded="p.id === focusKey"
                            :can-decide="rights.decide"
                            :busy="busy === p.id"
                            :group="p.id === focusKey ? groupOf(store.pending, p.entry.item).length : 1"
                            v-on="suggestionHandlers(a, p.entry.item)"
                        />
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
                    </template>
                </article>
            </div>
        </div>
    </aside>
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
