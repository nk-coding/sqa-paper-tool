<script setup lang="ts">
import { computed, watch } from "vue";
import { useI18n } from "vue-i18n";
import { MessagesSquare } from "@lucide/vue";
import { Button } from "@/components/ui/button";
import { Tooltip, TooltipContent, TooltipTrigger } from "@/components/ui/tooltip";
import { countsFor, reviewMargin } from "@/lib/annotations/margin";
import { useAnnotations } from "./useAnnotations";

/**
 * Editor-toolbar button that shows/hides the review margin. The pill counts the active file's
 * items (open comments, claims, pending suggestions; amber while something waits for a decision);
 * the tooltip spells out the three numbers. The first file with items opens the margin once per
 * project (`reviewMargin.autoOpen`).
 */
const { ctx, store } = useAnnotations();
const { t } = useI18n();
reviewMargin.bind(ctx.projectId);

const counts = computed(() => countsFor(store, ctx.activeFileId.value));
watch(() => counts.value.total, (n) => reviewMargin.autoOpen(n), { immediate: true });
const label = computed(() => (reviewMargin.open ? t("annotations.toggle.hide") : t("annotations.toggle.show")));
</script>

<template>
    <Tooltip>
        <TooltipTrigger as-child>
            <Button
                variant="ghost"
                size="sm"
                class="h-7 gap-1 px-1.5"
                :class="reviewMargin.open && 'bg-accent text-accent-foreground'"
                :aria-pressed="reviewMargin.open"
                :aria-label="label"
                data-review-toggle
                @click="reviewMargin.toggle()"
            >
                <MessagesSquare class="size-4" />
                <span
                    v-if="counts.total"
                    class="rounded-full px-1.5 text-[11px] leading-4 font-medium tabular-nums"
                    :class="counts.pending ? 'bg-accent-amber/15 text-accent-amber' : 'bg-muted text-muted-foreground'"
                    data-review-count
                >{{ counts.total }}</span>
            </Button>
        </TooltipTrigger>
        <TooltipContent side="bottom">
            {{ label }} · {{ t("annotations.toggle.counts", { comments: counts.comments, claims: counts.claims, suggestions: counts.suggestions }) }}
        </TooltipContent>
    </Tooltip>
</template>
