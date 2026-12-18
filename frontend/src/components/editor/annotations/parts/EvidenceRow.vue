<script setup lang="ts">
import { useI18n } from "vue-i18n";
import { BookOpen, Plus, Trash2 } from "@lucide/vue";
import { TooltipButton } from "@/components/ui/button";
import { hasCrop } from "@/lib/annotations/display";
import { useAnnotationsStore } from "@/lib/annotations/store";
import { itemAddress } from "@/lib/paper";

/**
 * One evidence item (or a suggested candidate): address, sentence text or the figure/table
 * crop the reader shows, "open in reader", and remove (evidence) or add (candidate).
 */
const props = defineProps<{
    paperId?: string | null;
    paperRef: string;
    itemKey: string;
    kind?: string | null;
    text?: string | null;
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
        <button type="button" class="min-w-0 flex-1 text-left" @click="emit('open')">
            <p class="truncate text-muted-foreground">
                <span class="font-mono">{{ itemAddress(paperRef, itemKey) }}</span>
                <template v-if="title"> · {{ title }}</template>
                <template v-if="score != null"> · {{ score.toFixed(2) }}</template>
            </p>
            <img v-if="crop()" :src="cropUrl()" alt="" loading="lazy" class="my-1 max-h-24 rounded border bg-white object-contain" />
            <p v-if="text" class="line-clamp-3 leading-snug">{{ text }}</p>
        </button>
        <TooltipButton variant="ghost" size="icon-xs" :tooltip="t('annotations.claims.openInReader')" @click="emit('open')"><BookOpen /></TooltipButton>
        <TooltipButton v-if="canEdit && mode === 'evidence'" variant="ghost" size="icon-xs" class="opacity-0 group-hover:opacity-100 phone:opacity-100" :tooltip="t('annotations.claims.removeEvidence')" @click="emit('remove')"><Trash2 /></TooltipButton>
        <TooltipButton v-if="canEdit && mode === 'candidate'" variant="ghost" size="icon-xs" :tooltip="t('annotations.claims.addEvidence')" @click="emit('add')"><Plus /></TooltipButton>
    </li>
</template>
