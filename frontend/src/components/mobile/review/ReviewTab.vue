<script setup lang="ts">
/**
 * The Review tab (ADR 7 §3): the document's review items as rows, filtered by Comments & suggestions
 * (the default) · Claims · All and "open only" (reviewList.ts). A row opens its thread, suggestion or
 * claim in the item sheet, where suggestions are accepted or rejected.
 */
import { computed } from "vue";
import { useI18n } from "vue-i18n";
import Segmented from "@/components/editor/shell/Segmented.vue";
import { useAnnotations } from "@/components/editor/annotations/useAnnotations";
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
        <MobileTopBar :title="t('mobile.review.title')" :subtitle="a.ctx.title.value">
            <template #action>
                <button
                    type="button"
                    class="h-9 shrink-0 rounded-md px-3 text-[13px] font-medium"
                    :class="reviewTab.openOnly ? 'bg-background text-foreground shadow-xs' : 'text-muted-foreground'"
                    :aria-pressed="reviewTab.openOnly"
                    data-review-open-only
                    @click="reviewTab.openOnly = !reviewTab.openOnly"
                >{{ t("mobile.review.openOnly") }}</button>
            </template>
        </MobileTopBar>
        <div class="sheet mx-1.5 mb-1.5 flex min-h-0 flex-1 flex-col overflow-hidden">
            <div class="flex shrink-0 items-center bg-panel-header px-2 py-1">
                <Segmented v-model="reviewTab.filter" :options="options" :label="t('mobile.review.show')" class="w-full [&_button]:flex-auto [&_button]:justify-center" data-review-filter />
            </div>
            <div class="min-h-0 flex-1 overflow-y-auto">
                <ReviewList :rows="rows" :path-of="a.pathOf" />
            </div>
        </div>
    </div>
</template>
