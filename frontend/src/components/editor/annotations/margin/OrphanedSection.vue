<script setup lang="ts">
import { ref } from "vue";
import { useI18n } from "vue-i18n";
import { ChevronRight, Link2 } from "@lucide/vue";
import { TooltipButton } from "@/components/ui/button";
import type { Anchor } from "@/lib/annotations/types";
import type { MarginKind } from "@/lib/annotations/marginEntries";
import KindIcon from "./KindIcon.vue";
import QuoteText from "../parts/QuoteText.vue";

/**
 * Items of the file whose text is gone, pinned at the top of the margin (they have no line):
 * collapsible, each with its original quote and "Re-attach" (pick a new passage in the editor).
 * In the PDF layout's rail (`notInPdf`) it holds every item the PDF does not show — orphaned, in a
 * file the build does not typeset, or newer than its positions without SyncTeX — each with its file.
 */
defineProps<{ items: { key: string; kind: MarginKind; anchor: Anchor; path?: string | null }[]; canFix: (kind: MarginKind) => boolean; notInPdf?: boolean }>();
const emit = defineEmits<{ reattach: [key: string]; focus: [key: string] }>();
const { t } = useI18n();
const open = ref(false);
</script>

<template>
    <section v-if="items.length" class="shrink-0 border-b border-border">
        <button type="button" class="flex h-7 w-full items-center gap-1 px-2 text-[11px] font-medium text-muted-foreground hover:text-foreground" :aria-expanded="open" @click="open = !open">
            <ChevronRight class="size-3.5 transition-transform" :class="open && 'rotate-90'" />
            {{ t(notInPdf ? "annotations.margin.notInPdf" : "annotations.margin.orphaned", { n: items.length }) }}
        </button>
        <ul v-if="open" data-margin-scroll class="max-h-48 divide-y divide-border overflow-y-auto">
            <li v-for="it in items" :key="it.key" class="flex items-start gap-1.5 px-2 py-1.5">
                <KindIcon :kind="it.kind" class="mt-0.5" />
                <button type="button" class="min-w-0 flex-1 text-left" @click="emit('focus', it.key)">
                    <span v-if="it.path" class="block truncate font-mono text-[10px] text-muted-foreground">{{ it.path }}</span>
                    <QuoteText :text="it.anchor.quote" :lines="2" />
                </button>
                <TooltipButton v-if="canFix(it.kind)" variant="ghost" size="icon-xs" :tooltip="t('annotations.anchor.reattach')" @click="emit('reattach', it.key)"><Link2 /></TooltipButton>
            </li>
        </ul>
    </section>
</template>
