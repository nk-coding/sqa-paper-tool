<script setup lang="ts">
/**
 * A viewer's selection as evidence: its address (`src:<key>@<version>#<selector>`), copy,
 * *Link to claim…* and clear; without a selection a hint. The bar is always there, so selecting never
 * shifts the text under the pointer; the `end` slot holds the spans claims cite.
 */
import { ref } from "vue";
import { useI18n } from "vue-i18n";
import { Check, Copy, X } from "@lucide/vue";
import { TooltipButton } from "@/components/ui/button";
import { copyText } from "@/lib/paper";
import type { Claim } from "@/lib/annotations/types";
import LinkToClaimPopover from "./LinkToClaimPopover.vue";

const props = defineProps<{ address: string | null; hint: string; canLink: boolean }>();
const emit = defineEmits<{ clear: []; linked: [claim: Claim] }>();
const { t } = useI18n();
const copied = ref(false);

async function copy() {
    copied.value = !!props.address && (await copyText(props.address));
    window.setTimeout(() => (copied.value = false), 1200);
}
</script>

<template>
    <div class="flex h-9 shrink-0 items-center gap-1.5 border-b border-border px-2" data-source-selection>
        <template v-if="address">
            <span class="min-w-0 truncate rounded-md bg-accent-blue/10 px-1.5 py-0.5 font-mono text-[11px] text-accent-blue-ink" data-source-address>{{ address }}</span>
            <TooltipButton variant="ghost" size="icon-xs" :tooltip="t('sources.selection.copy')" @click="copy"><Check v-if="copied" /><Copy v-else /></TooltipButton>
            <LinkToClaimPopover v-if="canLink" :address="address" @linked="(c) => emit('linked', c)" />
            <TooltipButton variant="ghost" size="icon-xs" :tooltip="t('sources.selection.clear')" @click="emit('clear')"><X /></TooltipButton>
        </template>
        <span v-else class="truncate text-[11px] text-muted-foreground" data-source-selection-hint>{{ hint }}</span>
        <span class="ml-auto flex min-w-0 shrink items-center"><slot name="end" /></span>
    </div>
</template>
