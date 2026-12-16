<script setup lang="ts">
/**
 * What a comment or claim was first written about, once its passage reads differently: the original
 * words (a word diff against the text as it reads now, live while an editor shows it), when it was written, and the button to
 * see the passage in that moment's git snapshot. Nothing while the passage reads as it did. An inset
 * muted panel, so it reads as part of the card, not of the comment above it.
 */
import { computed, ref } from "vue";
import { useI18n } from "vue-i18n";
import { History } from "@lucide/vue";
import { TooltipButton } from "@/components/ui/button";
import { originChange } from "@/lib/annotations/origin";
import { useAnnotationsStore } from "@/lib/annotations/store";
import type { Anchor } from "@/lib/annotations/types";
import { formatShortDate } from "@/lib/format";
import AnchorOriginDialog from "./AnchorOriginDialog.vue";
import DiffPreview from "./DiffPreview.vue";
import QuoteText from "./QuoteText.vue";

/** `itemId`: the thread or claim, whose text an open editor reports live (else the anchor's quote counts). */
const props = defineProps<{ anchor: Anchor; itemId: string }>();
const { t, locale } = useI18n();
const store = useAnnotationsStore();
const now = computed(() => store.liveQuote(props.itemId) ?? props.anchor.quote);
const change = computed(() => originChange({ ...props.anchor, quote: now.value }));
const open = ref(false);
</script>

<template>
    <div v-if="change" class="space-y-1 rounded-md bg-muted/60 px-2 pt-0.5 pb-1.5" data-anchor-origin>
        <p class="flex min-h-6 items-center gap-1.5 text-[11px] text-muted-foreground">
            <span class="truncate font-medium">{{ t(`annotations.origin.${change}`, { path: anchor.original_path }) }}</span>
            <span v-if="anchor.created_at" class="shrink-0">· {{ formatShortDate(anchor.created_at, locale) }}</span>
            <TooltipButton variant="ghost" size="icon-xs" class="ml-auto" :tooltip="t('annotations.origin.history')" data-testid="anchor-origin-open" @click.stop="open = true"><History /></TooltipButton>
        </p>
        <DiffPreview v-if="change === 'changed'" :before="anchor.original_quote ?? ''" :after="now" />
        <QuoteText v-else :text="anchor.original_quote ?? ''" :lines="3" />
        <AnchorOriginDialog v-if="open" v-model:open="open" :anchor="anchor" />
    </div>
</template>
