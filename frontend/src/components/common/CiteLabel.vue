<script setup lang="ts">
/**
 * The short citation the compiled manuscript PDF uses for a paper ("[10]"), as a pill beside the paper's
 * name (lib/citeLabels.ts). By `paperId`, or by `citeKey` where only the `\\cite` is at hand. A paper the
 * PDF does not cite says so with `showUncited`, so a missing number is never a riddle; nothing is drawn
 * while no labels are known. Not to be confused with the blue pills inside an evidence sentence
 * (CitedText.vue): those are the cited paper's own numbering.
 */
import { computed } from "vue";
import { useI18n } from "vue-i18n";
import { TooltipHint } from "@/components/ui/tooltip";
import { useCiteLabelsStore } from "@/lib/citeLabels";

defineOptions({ inheritAttrs: false }); // TooltipHint has no element of its own: classes go on the pill
const props = defineProps<{ paperId?: string | null; citeKey?: string; showUncited?: boolean }>();
const { t } = useI18n();
const store = useCiteLabelsStore();
const label = computed(() => (props.citeKey ? store.ofKey(props.citeKey) : store.ofPaper(props.paperId)));
const uncited = computed(() => !label.value && !!props.showUncited && store.known());
</script>

<template>
    <TooltipHint v-if="label" :text="t('annotations.citeLabel.hint', { label })">
        <span class="inline-block max-w-40 shrink-0 truncate rounded-sm bg-foreground/10 px-1 align-bottom font-mono text-[11px] font-medium text-foreground" data-cite-label v-bind="$attrs">{{ label }}</span>
    </TooltipHint>
    <TooltipHint v-else-if="uncited" :text="t('annotations.citeLabel.uncitedHint')">
        <span class="inline-block shrink-0 rounded-sm bg-muted px-1 align-bottom text-[10px] font-normal text-muted-foreground" data-cite-label-none v-bind="$attrs">{{ t("annotations.citeLabel.uncited") }}</span>
    </TooltipHint>
</template>
