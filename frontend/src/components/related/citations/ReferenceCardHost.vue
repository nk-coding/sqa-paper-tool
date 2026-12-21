<script setup lang="ts">
/**
 * One reference card for a surface (a paper's PDF, an evidence list, a reading text): markers inside it
 * (PaperPdf, CitedText) show their card here (provide/inject). A host inside another reuses the outer
 * one's card. Actions: *Open* the project paper in the Literature reader; *Show in the reference list*
 * scrolls the citing paper's PDF to the entry when that PDF is on screen, else opens the reader there;
 * *Add to Literature* (useAddCitedWork), which searches the work for the citing sentence: found without
 * a claim, the reader opens at the best passage with the others marked.
 */
import { inject, provide, watch } from "vue";
import { useRouter } from "vue-router";
import { usePdfStore } from "@/stores/pdf";
import type { PaperReference } from "@/lib/paperCitations";
import { useRelated } from "../context";
import ReferenceCard from "./ReferenceCard.vue";
import { REFERENCE_CARD, type ReferenceCardApi } from "./inject";
import { useAddCitedWork } from "./useAddCitedWork";
import { useReferenceCard } from "./useReferenceCard";

/** `prefetch`: a paper whose markers are loaded right away (a PDF's: a tap is hit-tested at once). */
const props = defineProps<{ prefetch?: string | null }>();
const outer = inject(REFERENCE_CARD, null);
const own = outer ? null : useReferenceCard();
const card: ReferenceCardApi = outer ?? own!;
if (own) provide(REFERENCE_CARD, own);

const ctx = useRelated();
watch(() => props.prefetch, (id) => id && !ctx.guest && void card.prefetch(id), { immediate: true });
const router = useRouter();
const pdf = usePdfStore();
const adder = useAddCitedWork();

function open(paperId: string) {
    card.dismiss();
    void router.push(ctx.to("paper", { paperId }));
}
function show(r: PaperReference) {
    const shown = card.card.value;
    if (!shown) return;
    card.dismiss();
    if (shown.inPdf && r.locator) pdf.openAt(shown.paperId, r.locator.page, { rects: r.locator.rects });
    else void router.push(ctx.to("paper", { paperId: shown.paperId }, { item: r.key }));
}
/** Adds the work and searches it; the card stays, now offers *Open* and follows the search. */
async function add(r: PaperReference) {
    const shown = card.card.value;
    const started = shown && (await adder.add(shown, r));
    if (!started) return;
    if (card.card.value === shown) card.card.value = started.card;
    const found = await adder.follow({ paperId: shown.paperId, refKey: r.key }, started.search);
    if (!found || card.card.value !== started.card) return; // closed meanwhile: no jump
    card.dismiss();
    const query = { item: found.best, ...(found.also.length ? { also: found.also.join(",") } : {}) };
    void router.push(ctx.to("paper", { paperId: found.paperId }, query));
}
</script>

<template>
    <slot :card="card" />
    <ReferenceCard
        v-if="own"
        :card="own.card.value"
        :phone="own.phone.value"
        :can-add="ctx.canEdit.value"
        :adding="adder.adding.value"
        :error="adder.error.value"
        :notice="adder.notice.value"
        @open="open"
        @show="show"
        @add="add"
        @enter="own.cardEnter"
        @leave="own.cardLeave"
        @close="own.dismiss"
    />
</template>
