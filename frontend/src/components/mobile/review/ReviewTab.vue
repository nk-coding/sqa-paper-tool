<script setup lang="ts">
/**
 * The Review tab (ADR 7 §3): the document's review items as rows, filtered by Comments & suggestions
 * (the default) · Claims · All and "open only" (reviewList.ts), both in one slim band over the list: the
 * switch at its start, "open only" as an icon toggle at its end (its name on long-press and to screen
 * readers, pressed while on). A row opens its thread, suggestion or claim in the item sheet, where
 * suggestions are accepted or rejected.
 */
import { computed } from "vue";
import { useI18n } from "vue-i18n";
import { CircleDot } from "@lucide/vue";
import { TooltipButton } from "@/components/ui/button";
import Segmented from "@/components/editor/shell/Segmented.vue";
import { useAnnotations } from "@/components/editor/annotations/useAnnotations";
import MobileBand from "../MobileBand.vue";
import MobileTopBar from "../MobileTopBar.vue";
import ReviewList from "./ReviewList.vue";
import { bindReviewTab, REVIEW_FILTERS, reviewRows, reviewTab } from "./reviewList";

const { t } = useI18n();
const a = useAnnotations();
bindReviewTab(a.ctx.projectId);

const LABELS = { pending: "mobile.review.commentsAndSuggestions", claims: "mobile.review.claims", all: "mobile.review.all" } as const;
const options = computed(() => REVIEW_FILTERS.map((value) => ({ value, label: t(LABELS[value]) })));
const rows = computed(() => reviewRows(a.store, reviewTab.filter, reviewTab.openOnly, a.pathOf));
</script>

<template>
    <div class="flex min-h-0 flex-1 flex-col" data-mobile-screen="review">
        <MobileTopBar :title="t('mobile.review.title')" :subtitle="a.ctx.title.value" />
        <div class="sheet mx-1.5 mb-1.5 flex min-h-0 flex-1 flex-col overflow-hidden">
            <MobileBand>
                <Segmented v-model="reviewTab.filter" :options="options" :label="t('mobile.review.show')" data-review-filter />
                <TooltipButton
                    variant="ghost"
                    size="icon-sm"
                    side="bottom"
                    align="end"
                    class="ml-auto size-7"
                    :class="reviewTab.openOnly ? 'bg-tab-active text-foreground shadow-xs hover:bg-tab-active' : 'text-muted-foreground'"
                    :tooltip="t('mobile.review.openOnly')"
                    :aria-pressed="reviewTab.openOnly"
                    data-review-open-only
                    @click="reviewTab.openOnly = !reviewTab.openOnly"
                ><CircleDot class="size-4" /></TooltipButton>
            </MobileBand>
            <div class="min-h-0 flex-1 overflow-y-auto">
                <ReviewList :rows="rows" :path-of="a.pathOf" />
            </div>
        </div>
    </div>
</template>
