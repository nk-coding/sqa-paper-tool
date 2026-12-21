<script setup lang="ts">
/**
 * The card of a citation marker (ADR 12 §3): for each reference the marker names, its entry (title,
 * authors, venue, year, DOI / arXiv links out; the raw entry when parsing was thin) and what can be
 * done: *Open* the project paper it is, or *Add to Literature* (editors) when it is none;
 * *Show in the reference list* of the citing paper. Floats under the marker on the desktop (the
 * pointer may move onto it); a bottom sheet on a phone.
 */
import { computed } from "vue";
import { useI18n } from "vue-i18n";
import { Sheet } from "@/components/ui/sheet";
import type { PaperReference } from "@/lib/paperCitations";
import type { ReferenceCardShown } from "./useReferenceCard";
import type { CardNotice } from "./useAddCitedWork";
import ReferenceEntry from "./ReferenceEntry.vue";

const props = defineProps<{
    card: ReferenceCardShown | null;
    phone: boolean;
    canAdd: boolean;
    adding?: string | null;
    error?: string | null;
    /** The search of a reference added from this card. */
    notice?: CardNotice | null;
}>();
const emit = defineEmits<{
    open: [paperId: string];
    add: [ref: PaperReference];
    show: [ref: PaperReference];
    enter: [];
    leave: [];
    close: [];
}>();
const { t } = useI18n();

const GAP = 4;
const WIDTH = 384; // max-w-96
const place = computed(() => {
    const b = props.card?.box;
    if (!b) return { side: "bottom", style: {} };
    const below = b.bottom + 220 < window.innerHeight;
    const left = Math.max(8, Math.min(b.left, window.innerWidth - WIDTH - 8));
    return below
        ? { side: "bottom", style: { left: `${left}px`, top: `${b.bottom + GAP}px` } }
        : { side: "top", style: { left: `${left}px`, bottom: `${window.innerHeight - b.top + GAP}px` } };
});
const shownNotice = computed(() => {
    const n = props.notice;
    return n && props.card?.paperId === n.paperId && props.card.references.some((r) => r.key === n.refKey) ? n : null;
});
const sheetOpen = computed({ get: () => props.phone && !!props.card, set: (v) => !v && emit("close") });
</script>

<template>
    <Sheet v-if="phone" v-model:open="sheetOpen" :title="card ? t('library.citations.title', { marker: card.label }) : ''">
        <div v-if="card" class="flex flex-col gap-3 p-3 text-sm" data-reference-card>
            <ReferenceEntry
                v-for="r in card.references"
                :key="r.key"
                :entry="r"
                :can-add="canAdd"
                :adding="adding === r.key"
                @open="emit('open', $event)"
                @add="emit('add', r)"
                @show="emit('show', r)"
            />
            <p v-if="shownNotice" class="text-xs" :class="shownNotice.tone === 'error' ? 'text-destructive' : 'text-muted-foreground'" role="status" data-reference-notice>{{ shownNotice.text }}</p>
            <p v-if="error" class="text-xs text-destructive" role="alert">{{ error }}</p>
        </div>
    </Sheet>
    <Teleport v-else to="body">
        <Transition name="motion-anchored">
            <div
                v-if="card"
                data-reference-card
                :data-side="place.side"
                class="motion-anchored fixed z-(--z-popover) flex max-w-96 flex-col gap-2.5 rounded-md border bg-popover p-2.5 text-xs text-popover-foreground shadow-md"
                :style="place.style"
                @pointerenter="emit('enter')"
                @pointerleave="emit('leave')"
            >
                <p class="font-mono text-[11px] text-muted-foreground">{{ card.label }}</p>
                <ReferenceEntry
                    v-for="r in card.references"
                    :key="r.key"
                    :entry="r"
                    :can-add="canAdd"
                    :adding="adding === r.key"
                    @open="emit('open', $event)"
                    @add="emit('add', r)"
                    @show="emit('show', r)"
                />
                <p v-if="shownNotice" :class="shownNotice.tone === 'error' ? 'text-destructive' : 'text-muted-foreground'" role="status" data-reference-notice>{{ shownNotice.text }}</p>
                <p v-if="error" class="text-destructive" role="alert">{{ error }}</p>
            </div>
        </Transition>
    </Teleport>
</template>
