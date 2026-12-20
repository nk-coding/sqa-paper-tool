<script setup lang="ts">
/**
 * One item of the Review panel (ADR 11 §2): the compact row (ReviewRow, `dense`), its hover actions
 * at the row's end (resolve a comment; accept or reject a suggestion), and, while it is the focused
 * item, the full card below it (ReviewItemBody), with the re-attach form while it is re-attached and,
 * in the *PDF* layout, *Show in source*. The row is marked while the pointer rests on its highlight or
 * PDF mark (`hoveredItem`) or the editor's cursor is in it (`caretItem`). A paper item or source span
 * dragged from the literature onto a claim's row joins its evidence (useEvidenceCardDrop).
 */
import { computed } from "vue";
import { useI18n } from "vue-i18n";
import { Check, FileCode, X } from "@lucide/vue";
import { Button, TooltipButton } from "@/components/ui/button";
import type { MarginEntry } from "@/lib/annotations/marginEntries";
import ReviewRow from "@/components/mobile/review/ReviewRow.vue";
import type { useClaimActions } from "../claimActions";
import { caretItem, hoveredItem } from "../editor/hover";
import { suggestionHandlers, threadHandlers } from "../margin/handlers";
import type { useEvidenceCardDrop } from "../margin/useEvidenceCardDrop";
import ReattachForm from "../parts/ReattachForm.vue";
import type { useAnnotations } from "../useAnnotations";
import ReviewItemBody from "./ReviewItemBody.vue";

const props = defineProps<{
    entry: MarginEntry;
    a: ReturnType<typeof useAnnotations>;
    claimActions: ReturnType<typeof useClaimActions>;
    inGroup: boolean;
    pdfLayout: boolean;
    drop: ReturnType<typeof useEvidenceCardDrop>;
}>();
const emit = defineEmits<{ open: [] }>();
const { t } = useI18n();
const { store, rights, busy, confirmReattach } = props.a;

/** Open while focused, unless a draft is being written in the panel. */
const expanded = computed(() => store.focus?.id === props.entry.key && !(store.draft && !store.draft.at));
const marked = computed(() => props.entry.key === hoveredItem.value || props.entry.key === caretItem.value);
const path = computed(() => props.a.pathOf(props.entry.item.anchor.file_id) || props.entry.item.anchor.path || "");
const on = computed(() => {
    const e = props.entry;
    if (e.kind === "thread") return threadHandlers(props.a, e.item);
    if (e.kind === "suggestion") return suggestionHandlers(props.a, e.item);
    return props.claimActions.handlers(e.item);
});
const thread = computed(() => (props.entry.kind === "thread" ? props.entry.item : null));
const suggestion = computed(() => (props.entry.kind === "suggestion" ? props.entry.item : null));
const resolve = () => thread.value && threadHandlers(props.a, thread.value).resolve();
const decide = (verdict: "accept" | "reject") => suggestion.value && suggestionHandlers(props.a, suggestion.value)[verdict]();
const claim = computed(() => (props.entry.kind === "claim" ? props.entry.item : null));
const dropping = computed(() => props.drop.over.value === props.entry.key);
const actions = computed(() => (thread.value ? rights.value.comment && !thread.value.resolved_at : !!suggestion.value && rights.value.decide));
</script>

<template>
    <div
        class="border-b border-border/60"
        :class="dropping && 'ring-2 ring-primary ring-inset'"
        :data-review-item="entry.key"
        :data-expanded="expanded || undefined"
        :data-evidence-drop="dropping || undefined"
        @dragover="claim && drop.dragover(claim, $event)"
        @dragleave="claim && drop.dragleave(claim, $event)"
        @drop="claim && drop.drop(claim, $event)"
    >
        <div data-row class="row-focus group relative" :data-hovered="marked || undefined">
            <ReviewRow
                :entry="entry"
                :path="path"
                dense
                nested
                :in-group="inGroup"
                :current="expanded"
                class="group-data-hovered:bg-accent/60"
                :class="expanded && 'bg-accent/40'"
                @open="emit('open')"
            />
            <div
                v-if="actions"
                class="absolute top-1 right-1.5 hidden items-center gap-0.5 rounded-md bg-popover/95 p-0.5 shadow-xs ring-1 ring-border focus-within:flex group-hover:flex"
                data-row-actions
            >
                <TooltipButton
                    v-if="thread"
                    variant="ghost"
                    size="icon-xs"
                    :disabled="busy === entry.key"
                    :tooltip="t('annotations.comments.resolve')"
                    data-row-resolve
                    @click.stop="resolve"
                ><Check /></TooltipButton>
                <template v-else-if="suggestion">
                    <TooltipButton variant="ghost" size="icon-xs" :disabled="busy === entry.key" :tooltip="t('annotations.review.accept')" data-row-accept @click.stop="decide('accept')"><Check /></TooltipButton>
                    <TooltipButton variant="ghost" size="icon-xs" :disabled="busy === entry.key" :tooltip="t('annotations.review.reject')" data-row-reject @click.stop="decide('reject')"><X /></TooltipButton>
                </template>
            </div>
        </div>
        <div v-if="expanded" class="border-l-2 border-l-ring/60 px-3 pt-1 pb-3 text-xs [&_:is(input,textarea)]:cursor-text" data-review-body>
            <ReviewItemBody :entry="entry" :a="a" :claim-actions="claimActions" :on="on" :path="path" />
            <Button
                v-if="pdfLayout && entry.item.anchor.file_id"
                variant="ghost"
                size="xs"
                class="mt-1.5 -ml-1 text-muted-foreground"
                data-show-in-source
                @click.stop="a.reveal(entry.kind, entry.key, entry.item.anchor)"
            >
                <FileCode />{{ t("annotations.margin.showInSource") }}
            </Button>
            <ReattachForm
                v-if="store.reattaching?.id === entry.key"
                class="mt-2"
                :target="store.reattaching"
                :picked="store.picked"
                :busy="busy === 'reattach'"
                @confirm="confirmReattach"
                @cancel="store.cancelReattach()"
            />
        </div>
    </div>
</template>
