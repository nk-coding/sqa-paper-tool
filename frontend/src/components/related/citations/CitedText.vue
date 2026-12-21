<script setup lang="ts">
/**
 * A paper sentence with its citation markers as pills (ADR 12 §4): hovering a pill shows the
 * reference card of the surface (ReferenceCardHost), a click or tap pins it. Without markers it is the
 * plain text. `sentence`: its item key; `claimId`: the sentence is a claim's evidence (what is found in
 * a cited work is proposed for that claim).
 */
import { computed, inject } from "vue";
import { splitAtMarkers } from "@/lib/paperCitations";
import type { CitationMarker } from "@/types";
import { REFERENCE_CARD } from "./inject";
import type { PillAt } from "./useReferenceCard";

const props = defineProps<{ text: string; citations?: readonly CitationMarker[] | null; paperId: string | null; sentence: string; claimId?: string | null }>();
const card = inject(REFERENCE_CARD, null);
const parts = computed(() => (card && props.paperId ? splitAtMarkers(props.text, props.citations ?? []) : [{ text: props.text }]));
const at = (): PillAt => ({ paperId: props.paperId!, sentence: props.sentence, claimId: props.claimId ?? null });
</script>

<template>
    <template v-for="(p, i) in parts" :key="i">
        <button
            v-if="'refKeys' in p"
            type="button"
            class="mx-px inline rounded-sm bg-accent-blue/12 px-0.5 font-mono text-[0.92em] text-accent-blue hover:bg-accent-blue/20"
            data-inline-target
            :data-cite-marker="p.marker"
            @pointerenter="(e: PointerEvent) => card!.pill.enter(at(), p.refKeys, p.marker, e.currentTarget as HTMLElement)"
            @pointerleave="card!.pill.leave"
            @click.stop="(e: MouseEvent) => card!.pill.click(at(), p.refKeys, p.marker, e.currentTarget as HTMLElement)"
        >{{ p.text }}</button>
        <template v-else>{{ p.text }}</template>
    </template>
</template>
