<script setup lang="ts">
import { useI18n } from "vue-i18n";
import { BookOpen, Plus, Trash2 } from "@lucide/vue";
import { TooltipButton } from "@/components/ui/button";
import { hasCrop } from "@/lib/annotations/display";
import { useAnnotationsStore } from "@/lib/annotations/store";
import { itemAddress } from "@/lib/paper";
import CiteLabel from "@/components/common/CiteLabel.vue";
import CitedText from "@/components/related/citations/CitedText.vue";
import type { CitationMarker } from "@/types";

/**
 * One evidence item (or a suggested candidate): address, sentence text or the figure/table
 * crop the reader shows, "open in reader", and remove (evidence) or add (candidate). The sentence's
 * citation markers are pills with the reference card of the surrounding ReferenceCardHost (ADR 12 §4).
 */
const props = defineProps<{
    paperId?: string | null;
    paperRef: string;
    itemKey: string;
    kind?: string | null;
    text?: string | null;
    citations?: CitationMarker[];
    /** The claim this is evidence of (what the reference card finds is proposed for it). */
    claimId?: string | null;
    title?: string | null;
    score?: number | null;
    mode: "evidence" | "candidate";
    canEdit: boolean;
}>();
const emit = defineEmits<{ open: []; remove: []; add: [] }>();
const { t } = useI18n();
const store = useAnnotationsStore();
const crop = () => !!props.paperId && hasCrop(props.kind, props.itemKey);
const cropUrl = () => store.api().papers.imageUrl(props.paperId!, props.itemKey);
</script>

<template>
    <li class="group flex items-start gap-2 py-1 text-xs">
        <div role="button" tabindex="0" class="min-w-0 flex-1 cursor-pointer text-left" @click="emit('open')" @keydown.enter.self="emit('open')" @keydown.space.self.prevent="emit('open')">
            <p class="truncate text-muted-foreground">
                <CiteLabel :paper-id="paperId" show-uncited class="mr-1" />
                <span class="font-mono">{{ itemAddress(paperRef, itemKey) }}</span>
                <template v-if="title"> · {{ title }}</template>
                <template v-if="score != null"> · {{ score.toFixed(2) }}</template>
            </p>
            <img v-if="crop()" :src="cropUrl()" alt="" loading="lazy" class="my-1 max-h-24 rounded border bg-white object-contain" />
            <p v-if="text" class="line-clamp-3 leading-snug" data-evidence-text><CitedText :text="text" :citations="citations" :paper-id="paperId ?? null" :sentence="itemKey" :claim-id="claimId" /></p>
        </div>
        <TooltipButton variant="ghost" size="icon-xs" :tooltip="t('annotations.claims.openInReader')" @click="emit('open')"><BookOpen /></TooltipButton>
        <TooltipButton v-if="canEdit && mode === 'evidence'" variant="ghost" size="icon-xs" class="opacity-0 group-hover:opacity-100 phone:opacity-100" :tooltip="t('annotations.claims.removeEvidence')" @click="emit('remove')"><Trash2 /></TooltipButton>
        <TooltipButton v-if="canEdit && mode === 'candidate'" variant="ghost" size="icon-xs" :tooltip="t('annotations.claims.addEvidence')" @click="emit('add')"><Plus /></TooltipButton>
    </li>
</template>
