<script setup lang="ts">
/**
 * Related work overview: the main area while no paper is selected (docs/REORG.md §1, §6).
 * The papers themselves live in ONE list, the side panel (RelatedPanel); selecting one opens
 * it here (`related/:paperId`, RelatedPaperView). Tabs: Search in papers (hybrid search over
 * all of the project's analysed papers, every hit opens the reader at its place), Claims and
 * References (the review stream's overviews, manuscript only), as the main area's part of the
 * workbench's top bar (with the chat toggle). With the side panel collapsed the bar offers "show list".
 */
import { computed, ref, watch } from "vue";
import { useI18n } from "vue-i18n";
import { useRoute, useRouter } from "vue-router";
import { watchDebounced } from "@vueuse/core";
import { Search } from "@lucide/vue";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import ClaimsOverview from "@/components/editor/annotations/ClaimsOverview.vue";
import ReferencesTab from "@/components/editor/annotations/ReferencesTab.vue";
import RelatedSearchHits from "@/components/related/RelatedSearchHits.vue";
import WorkbenchBar from "@/components/editor/shell/WorkbenchBar.vue";
import ShowListButton from "@/components/related/ShowListButton.vue";
import { useRelatedPapers } from "@/components/related/useRelatedPapers";
import { errorText } from "@/lib/api";
import { usePdfStore } from "@/stores/pdf";
import type { RelatedHit } from "@/types";

/** Route params arrive as props (the shell's `projectId` among them); the context carries them. */
defineProps<{ projectId?: string; token?: string }>();

type Tab = "search" | "claims" | "references";

const { t } = useI18n();
const route = useRoute();
const router = useRouter();
const pdf = usePdfStore();
const { ctx, store } = useRelatedPapers();

const tab = ref<Tab>(["claims", "references"].includes(String(route.query.tab)) ? (route.query.tab as Tab) : "search");
watch(tab, (v) => void router.replace({ query: { ...route.query, tab: v === "search" ? undefined : v } }));

// ---- Search inside the papers (hybrid, whole project) ----------------------------------------
const q = ref(typeof route.query.q === "string" ? route.query.q : "");
const hits = ref<RelatedHit[]>([]);
const searching = ref(false);
const searchError = ref<string | null>(null);
watchDebounced(q, async () => {
    const api = ctx.api.value;
    const query = q.value.trim();
    void router.replace({ query: { ...route.query, q: query || undefined } });
    if (!query || !api || ctx.guest) return void (hits.value = []);
    searching.value = true;
    searchError.value = null;
    try {
        hits.value = await api.searchAll(query);
    } catch (err) {
        searchError.value = errorText(err);
    } finally {
        searching.value = false;
    }
}, { debounce: 300, immediate: true });

function openHit(h: RelatedHit) {
    if (h.locator) pdf.openAt(h.paper_id, h.locator.page, { rects: h.locator.rects, quote: h.text });
    void router.push(ctx.to("paper", { paperId: h.paper_id }, { item: h.key }));
}

const ready = computed(() => store.counts.ready);
</script>

<template>
    <Tabs v-model="tab" class="flex h-full min-h-0 w-full flex-col gap-0" data-related-work>
        <WorkbenchBar>
            <ShowListButton />
            <TabsList class="h-7">
                <TabsTrigger value="search" class="text-xs">{{ t("library.tabs.search") }}</TabsTrigger>
                <TabsTrigger v-if="ctx.manuscript.value" value="claims" class="text-xs">{{ t("library.tabs.claims") }}</TabsTrigger>
                <TabsTrigger v-if="ctx.manuscript.value" value="references" class="text-xs">{{ t("library.tabs.references") }}</TabsTrigger>
            </TabsList>
        </WorkbenchBar>
        <div class="sheet flex min-h-0 flex-1 flex-col overflow-hidden">
            <TabsContent value="search" class="flex min-h-0 flex-1 flex-col">
                <div v-if="ctx.guest" class="flex flex-1 flex-col items-center justify-center gap-3 p-6 text-sm text-muted-foreground" data-related-overview>
                    <p>{{ t("library.overview.guest") }}</p>
                    <ShowListButton text :count="store.papers.length" />
                </div>
                <template v-else>
                    <div class="shrink-0 border-b px-3 py-2">
                        <label class="relative block max-w-2xl">
                            <Search class="pointer-events-none absolute top-1/2 left-2.5 size-3.5 -translate-y-1/2 text-muted-foreground" />
                            <input
                                v-model="q"
                                type="search"
                                :placeholder="t('library.search.placeholder')"
                                :aria-label="t('library.tabs.search')"
                                :disabled="!ready"
                                class="h-8 w-full rounded-md border border-input bg-background pr-2 pl-8 text-xs outline-none focus-visible:border-ring focus-visible:ring-3 focus-visible:ring-ring/50 disabled:opacity-50"
                                data-related-search
                            />
                        </label>
                    </div>
                    <RelatedSearchHits v-if="q.trim()" :hits="hits" :loading="searching" :error="searchError" @open="openHit" />
                    <div v-else class="flex flex-1 flex-col items-center justify-center gap-1.5 p-6 text-center text-sm text-muted-foreground" data-related-overview>
                        <p class="max-w-md">{{ ready ? t("library.search.hint", { n: ready }, ready) : t("library.search.noneReady") }}</p>
                        <p v-if="store.papers.length" class="max-w-md text-xs">{{ t("library.overview.pick") }}</p>
                        <ShowListButton text :count="store.papers.length" class="mt-2" />
                    </div>
                </template>
            </TabsContent>
            <TabsContent v-if="ctx.manuscript.value" value="claims" class="flex min-h-0 flex-1 flex-col">
                <ClaimsOverview />
            </TabsContent>
            <TabsContent v-if="ctx.manuscript.value" value="references" class="flex min-h-0 flex-1 flex-col">
                <ReferencesTab />
            </TabsContent>
        </div>
    </Tabs>
</template>
