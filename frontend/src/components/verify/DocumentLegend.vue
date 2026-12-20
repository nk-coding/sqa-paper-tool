<script setup lang="ts">
import { useI18n } from "vue-i18n";
import { FileWarning } from "@lucide/vue";
import { Switch } from "@/components/ui/switch";
import { Tooltip, TooltipContent, TooltipTrigger } from "@/components/ui/tooltip";
import ReviewPill from "@/components/editor/annotations/parts/ReviewPill.vue";
import type { CoverageCounts } from "./useDocumentMarks";

/**
 * Above Verify's PDF (ADR 9), one line: the switch "Mark all claims" and, while it is on, per mark
 * colour the state's icon pill (its label in a tooltip and for screen readers: colour is never the
 * only signal) and how many listed items have it; then how many listed items the shown PDF does not place (written after the build,
 * orphaned, or in a file it does not typeset).
 */
defineProps<{ counts: CoverageCounts }>();
const markAll = defineModel<boolean>("markAll", { required: true });
const { t } = useI18n();
</script>

<template>
    <div class="flex shrink-0 flex-wrap items-center gap-x-2.5 gap-y-1 text-[11px]" data-verify-document-legend>
        <label class="inline-flex items-center gap-1.5 text-muted-foreground" data-verify-mark-all>
            <Switch v-model="markAll" />{{ t("annotations.verify.view.markAll") }}
        </label>
        <template v-if="markAll">
            <Tooltip v-for="s in counts.states" :key="s.state">
                <TooltipTrigger as-child>
                    <span class="inline-flex items-center gap-1" tabindex="0" :data-legend-state="s.state">
                        <ReviewPill :state="s.state" compact /><span class="tabular-nums">{{ s.n }}</span>
                    </span>
                </TooltipTrigger>
                <TooltipContent>{{ t(`annotations.verification.marker.${s.state}`) }}</TooltipContent>
            </Tooltip>
            <Tooltip v-if="counts.statements">
                <TooltipTrigger as-child>
                    <span class="inline-flex items-center gap-1" tabindex="0" data-legend-state="statement">
                        <span class="inline-flex items-center rounded-full bg-accent-amber/15 px-1.5 py-0.5 text-accent-amber">
                            <FileWarning class="size-3" aria-hidden="true" /><span class="sr-only">{{ t("annotations.verify.statement") }}</span>
                        </span>
                        <span class="tabular-nums">{{ counts.statements }}</span>
                    </span>
                </TooltipTrigger>
                <TooltipContent>{{ t("annotations.verify.statement") }}</TooltipContent>
            </Tooltip>
            <span v-if="counts.notInPdf" class="text-muted-foreground" data-legend-missing>{{ t("annotations.verify.view.countNotInPdf", { n: counts.notInPdf }) }}</span>
        </template>
    </div>
</template>
