<script setup lang="ts">
/**
 * The Claims area on a phone (ADR 7 §3): the queue (filter, progress) across the screen; a row opens the
 * claim screen (MobileClaim) with its verdict buttons. The same queue as the desktop's (useVerifyQueue,
 * the selected item and filter in the query, useVerifyHistory); `?open=1` marks the claim screen, so
 * the phone's back goes from a claim to the queue. Validation groups, the checker-status and file
 * filters and "Citations without claim" stay on the desktop; share-link guests read the queue.
 */
import { computed, ref, watch } from "vue";
import { useI18n } from "vue-i18n";
import { useRoute, useRouter, type LocationQuery } from "vue-router";
import QueueList from "@/components/verify/QueueList.vue";
import ReviewStateSelect from "@/components/verify/ReviewStateSelect.vue";
import { VERIFY_FILTERS } from "@/lib/annotations/types";
import { queueQuery, queueStart, useVerifyHistory } from "@/components/verify/useVerifyHistory";
import { useVerifyQueue } from "@/components/verify/useVerifyQueue";
import MobileBand from "../MobileBand.vue";
import MobileTopBar from "../MobileTopBar.vue";
import MobileClaim from "./MobileClaim.vue";

const { t } = useI18n();
const route = useRoute();
const router = useRouter();
const q = useVerifyQueue(queueStart(route.query));
const { a } = q;
const list = ref<InstanceType<typeof QueueList> | null>(null);
useVerifyHistory(q, list);
const canReview = computed(() => !a.ctx.shareToken && a.rights.value.comment);

const opened = computed(() => route.query.open === "1" && !!q.current.value);
const withoutOpen = (query: LocationQuery): LocationQuery => {
    const { open: _open, ...rest } = query;
    return rest;
};
/**
 * One tap opens the claim: the push carries it, and the selection follows the address (below). Selecting
 * first would make useVerifyHistory replace the address with the new item, and that later navigation
 * cancels the pending push, so the tap only selected the row.
 */
function openItem(id: string) {
    void router.push({ query: { ...queueQuery(route.query, id, q.filter.value), open: "1" } });
}
watch(() => route.query.item, (id) => {
    if (typeof id === "string" && id && id !== q.currentId.value) q.currentId.value = id;
}, { flush: "sync" });
const progress = computed(() => t("annotations.verify.progress", { done: q.done.value.done, total: q.done.value.total }));
const title = computed(() =>
    opened.value ? t("annotations.verify.position", { n: q.index.value + 1, total: q.items.value.length }) : t("annotations.verify.title"));
const subtitle = computed(() => {
    const item = q.current.value;
    if (!opened.value || !item) return progress.value;
    return item.context ? `${item.anchor.path}:${item.context.line}` : item.anchor.path ?? "";
});
</script>

<template>
    <div class="flex min-h-0 flex-1 flex-col" data-mobile-screen="verify" data-verify-view>
        <MobileTopBar
            :title="title"
            :subtitle="subtitle"
            :back="opened ? { query: withoutOpen(route.query) } : { name: 'projects' }"
            :back-label="opened ? t('mobile.verify.backToQueue') : t('mobile.top.backToProjects')"
        />
        <div class="sheet mx-1.5 mb-1.5 flex min-h-0 flex-1 flex-col overflow-hidden">
            <p v-if="q.loading.value" class="p-6 text-sm text-muted-foreground">{{ t("shell.common.loading") }}</p>
            <p v-else-if="!q.queue.value?.items.length" class="p-6 text-center text-sm text-muted-foreground">{{ t("annotations.verify.noClaims") }}</p>
            <MobileClaim v-else-if="opened" :q="q" :can-review="canReview" />
            <template v-else>
                <MobileBand data-verify-progress>
                    <ReviewStateSelect v-model="q.filter.value" :counts="q.counts.value" :filters="VERIFY_FILTERS" />
                </MobileBand>
                <QueueList ref="list" :items="q.items.value" :current-id="q.current.value?.id ?? null" @select="openItem" />
                <p v-if="!q.items.value.length" class="p-3 text-xs text-muted-foreground">{{ t("annotations.verify.empty") }}</p>
            </template>
        </div>
    </div>
</template>
