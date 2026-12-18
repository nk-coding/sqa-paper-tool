<script setup lang="ts">
/**
 * The paper's extracted structure beside the reader: outline, figures, tables,
 * equations, references and the processing state. A row click asks the reader
 * (pdf store) to jump to the item's page and paint its locator rects; the
 * copy action puts the agent address `ref#key` on the clipboard. Editors drag a row (not a
 * reference) into the manuscript to cite it with the item as evidence (`useEvidenceDrag`).
 */
import { computed, ref } from "vue";
import { useI18n } from "vue-i18n";
import { Copy } from "@lucide/vue";
import { TooltipButton } from "@/components/ui/button";
import Findable from "@/components/common/find/Findable.vue";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { copyText, itemAddress } from "@/lib/paper";
import { useRowListKeys } from "@/lib/rowList";
import { useEvidenceDrag } from "@/components/related/useEvidenceDrag";
import { usePdfStore } from "@/stores/pdf";
import type { Item, Structure } from "@/types";

const props = defineProps<{
    paperId: string;
    structure: Structure | null;
    error?: string | null;
    /** Image URL of a figure / table item (project-scoped reader route). */
    imageUrl: (key: string) => string;
}>();
const { t } = useI18n();
const pdf = usePdfStore();
const tab = ref("outline");
const tabs = ref<InstanceType<typeof Tabs> | null>(null);
useRowListKeys(() => tabs.value?.$el as HTMLElement | undefined);
const drag = useEvidenceDrag();
/** References are the paper's own bibliography, not evidence for a claim. */
const draggable = (k: string) => drag.enabled.value && !!props.structure && k !== "references";
function dragItem(e: DragEvent, item: Item) {
    if (props.structure) drag.start(e, { id: props.paperId, ref: props.structure.ref }, item);
}

const lists = computed(() => ({
    outline: props.structure?.outline ?? [],
    figures: props.structure?.figures ?? [],
    tables: props.structure?.tables ?? [],
    equations: props.structure?.equations ?? [],
    references: props.structure?.references ?? [],
}));
const embedding = computed(() => props.structure?.processing?.ingest?.embedding ?? null);
const warnings = computed(() => props.structure?.processing?.ingest?.warnings ?? []);
const TABS = ["outline", "figures", "tables", "equations", "references"] as const;

function open(item: Item) {
    if (!item.locator) return;
    pdf.openAt(props.paperId, item.locator.page, { rects: item.locator.rects, quote: item.text ?? undefined });
}
function copy(item: Item) {
    if (props.structure) void copyText(itemAddress(props.structure.ref, item.key));
}
function indent(item: Item & { level?: number }) {
    return { paddingLeft: `${0.75 + Math.max(0, (item.level ?? 1) - 1) * 0.75}rem` };
}
</script>

<template>
    <Tabs ref="tabs" v-model="tab" class="flex h-full min-h-0 flex-col gap-0">
        <div class="scrollbar-none flex h-10 shrink-0 items-center overflow-x-auto bg-panel-header px-2">
            <TabsList class="h-8 shrink-0">
                <TabsTrigger v-for="k in TABS" :key="k" :value="k" class="px-1.5 text-xs">
                    {{ t(`library.paper.tabs.${k}`) }}
                    <span v-if="k !== 'outline' && lists[k].length" class="ml-1 text-[10px] text-muted-foreground tabular-nums">{{ lists[k].length }}</span>
                </TabsTrigger>
                <TabsTrigger value="processing" class="px-1.5 text-xs">{{ t("library.paper.tabs.processing") }}</TabsTrigger>
            </TabsList>
        </div>
        <p v-if="error" class="p-3 text-xs text-destructive">{{ error }}</p>
        <p v-else-if="!structure" class="p-3 text-xs text-muted-foreground">{{ t("library.paper.notReady") }}</p>
        <p v-else-if="structure.missing_layers.length" class="bg-accent-amber/10 px-3 py-2 text-xs text-accent-amber" data-partial>
            {{ t("library.paper.partial") }}
        </p>

        <!-- Ctrl/Cmd+F finds in the open tab's rows. -->
        <Findable class="min-h-0 flex-1">
            <TabsContent v-for="k in TABS" :key="k" :value="k" class="min-h-0 flex-1 overflow-auto">
                <p v-if="structure && !lists[k].length" class="p-3 text-xs text-muted-foreground">{{ t("library.paper.emptyTab") }}</p>
                <ul class="divide-y">
                    <li
                        v-for="item in lists[k]"
                        :key="item.key"
                        class="group row-focus flex items-start gap-2 py-1.5 pr-2"
                        :class="draggable(k) && 'cursor-grab active:cursor-grabbing'"
                        :style="k === 'outline' ? indent(item) : { paddingLeft: '0.75rem' }"
                        :draggable="draggable(k) ? 'true' : undefined"
                        :data-item-key="item.key"
                        data-row
                        @dragstart="dragItem($event, item)"
                    >
                        <button type="button" class="min-w-0 flex-1 text-left" :disabled="!item.locator" data-row-main @click="open(item)">
                            <img
                                v-if="k === 'figures' || k === 'tables'"
                                :src="imageUrl(item.key)"
                                alt=""
                                draggable="false"
                                loading="lazy"
                                class="mb-1 max-h-32 rounded border bg-white object-contain"
                            />
                            <p class="text-xs font-medium">{{ item.label || item.key }}</p>
                            <p v-if="k !== 'outline' && item.text" class="line-clamp-3 text-xs text-muted-foreground">{{ item.text }}</p>
                            <p v-if="k === 'equations' && item.data?.latex" class="font-mono text-[11px] text-muted-foreground">{{ item.data.latex }}</p>
                        </button>
                        <span v-if="item.locator" class="shrink-0 text-[11px] text-muted-foreground tabular-nums">{{ t("library.paper.page", { page: item.locator.page }) }}</span>
                        <TooltipButton variant="ghost" size="icon-sm" :tooltip="t('library.paper.copyAddress')" class="opacity-0 group-hover:opacity-100 phone:opacity-100 focus-visible:opacity-100" @click="copy(item)">
                            <Copy class="size-3.5" />
                        </TooltipButton>
                    </li>
                </ul>
            </TabsContent>

            <TabsContent value="processing" class="min-h-0 flex-1 overflow-auto p-3 text-xs">
                <dl v-if="structure?.processing" class="grid grid-cols-[auto_1fr] gap-x-3 gap-y-1">
                    <dt class="text-muted-foreground">{{ t("library.paper.processing.status") }}</dt>
                    <dd>{{ structure.processing.status }}</dd>
                    <template v-if="structure.processing.processed_at">
                        <dt class="text-muted-foreground">{{ t("library.paper.processing.processedAt") }}</dt>
                        <dd>{{ structure.processing.processed_at }}</dd>
                    </template>
                    <template v-if="structure.processing.error">
                        <dt class="text-muted-foreground">{{ t("library.paper.processing.error") }}</dt>
                        <dd class="text-destructive">{{ structure.processing.error }}</dd>
                    </template>
                    <template v-if="embedding">
                        <dt class="text-muted-foreground">{{ t("library.paper.processing.searchable") }}</dt>
                        <dd :class="embedding.embedded < embedding.total && 'text-accent-amber'">
                            {{ t("library.paper.processing.searchableCount", { n: embedding.embedded, total: embedding.total }) }}
                        </dd>
                    </template>
                    <template v-for="s in structure.processing.steps ?? []" :key="s.name">
                        <dt class="text-muted-foreground">{{ s.name }}</dt>
                        <dd>{{ s.status }}</dd>
                    </template>
                    <template v-if="warnings.length">
                        <dt class="text-muted-foreground">{{ t("library.paper.processing.warnings") }}</dt>
                        <dd>
                            <ul class="space-y-0.5">
                                <li v-for="(w, i) in warnings" :key="i" class="text-muted-foreground">{{ w }}</li>
                            </ul>
                        </dd>
                    </template>
                </dl>
            </TabsContent>
        </Findable>
    </Tabs>
</template>
