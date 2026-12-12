<script setup lang="ts">
/**
 * Hits of the hybrid search over the project's related work, grouped per
 * paper: each sentence (or figure, table …) opens the reader at its place. Editors drag a hit
 * into the manuscript to cite it with the item as evidence (`useEvidenceDrag`).
 */
import { computed, ref } from "vue";
import { useI18n } from "vue-i18n";
import { useRowListKeys } from "@/lib/rowList";
import type { RelatedHit } from "@/types";
import { useEvidenceDrag } from "./useEvidenceDrag";

const props = defineProps<{ hits: RelatedHit[]; loading?: boolean; error?: string | null }>();
const emit = defineEmits<{ open: [hit: RelatedHit] }>();
const { t } = useI18n();
const drag = useEvidenceDrag();
const dragHit = (e: DragEvent, h: RelatedHit) => drag.start(e, { id: h.paper_id, ref: h.ref }, h);
const list = ref<HTMLElement | null>(null);
useRowListKeys(list);

const groups = computed(() => {
    const by = new Map<string, { paperId: string; title: string; hits: RelatedHit[] }>();
    for (const h of props.hits) {
        if (!by.has(h.paper_id)) by.set(h.paper_id, { paperId: h.paper_id, title: h.title || h.ref, hits: [] });
        by.get(h.paper_id)!.hits.push(h);
    }
    return [...by.values()];
});
</script>

<template>
    <div ref="list" class="min-h-0 flex-1 overflow-auto" data-related-hits>
        <p v-if="error" class="px-3 py-2 text-xs text-destructive">{{ error }}</p>
        <p v-else-if="loading && !hits.length" class="p-4 text-xs text-muted-foreground">{{ t("shell.common.loading") }}</p>
        <p v-else-if="!hits.length" class="p-6 text-center text-sm text-muted-foreground">{{ t("library.search.empty") }}</p>
        <section v-for="g in groups" :key="g.paperId" class="border-b">
            <p class="truncate bg-panel-header px-3 py-1.5 text-xs font-medium">{{ g.title }}</p>
            <ul class="divide-y">
                <li
                    v-for="h in g.hits"
                    :key="h.key"
                    :draggable="drag.enabled.value ? 'true' : undefined"
                    :data-item-key="h.key"
                    @dragstart="dragHit($event, h)"
                >
                    <button type="button" class="row-focus flex w-full gap-3 px-3 py-1.5 text-left text-xs hover:bg-accent/60" data-row @click="emit('open', h)">
                        <span class="min-w-0 flex-1 leading-snug">
                            <span v-if="h.label" class="mr-1 font-medium">{{ h.label }}</span>{{ h.text }}
                        </span>
                        <span v-if="h.locator" class="shrink-0 text-[11px] text-muted-foreground tabular-nums">
                            {{ t("library.paper.page", { page: h.locator.page }) }}
                        </span>
                    </button>
                </li>
            </ul>
        </section>
    </div>
</template>
