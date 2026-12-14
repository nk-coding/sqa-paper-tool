<script setup lang="ts">
import { ref, watch } from "vue";
import { useI18n } from "vue-i18n";
import { X } from "@lucide/vue";
import { TooltipButton } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Tabs, TabsList, TabsTrigger } from "@/components/ui/tabs";
import SourcePicker from "@/components/sources/SourcePicker.vue";
import { errorText } from "@/lib/api";
import { useAnnotationsStore } from "@/lib/annotations/store";
import { paperTitle } from "@/lib/paper";
import type { Item, Paper } from "@/types";
import PaperSearch from "./PaperSearch.vue";

/**
 * Add evidence by hand, from either tab (pill tabs *Papers | Sources*, ADR 2 §11): find a paper of the
 * project's related work, then an item in it (search its sentences; without a query its figures and
 * tables are listed); or a project source, opened in its viewer to select a span (`attach` = its address).
 */
const emit = defineEmits<{ pick: [paper: Paper, item: Item]; attach: [address: string]; cancel: [] }>();
const tab = ref<"papers" | "sources">("papers");
const { t } = useI18n();
const store = useAnnotationsStore();
const papers = () => store.api().papers;

const paper = ref<Paper | null>(null);
const query = ref("");
const items = ref<Item[]>([]);
const error = ref<string | null>(null);
let timer: ReturnType<typeof setTimeout> | undefined;

async function load() {
    const p = paper.value;
    if (!p) return;
    try {
        const q = query.value.trim();
        if (q) items.value = await papers().search(p.id, q);
        else {
            const s = await papers().structure(p.id);
            items.value = [...s.figures, ...s.tables];
        }
        error.value = null;
    } catch (err) {
        error.value = errorText(err);
    }
}

watch(paper, () => {
    query.value = "";
    void load();
});
watch(query, () => {
    clearTimeout(timer);
    timer = setTimeout(load, 200);
});
</script>

<template>
    <div class="space-y-1.5 rounded-md border bg-background p-2" data-evidence-picker>
        <div class="flex items-center gap-1">
            <Tabs v-model="tab" class="shrink-0">
                <TabsList class="h-7">
                    <TabsTrigger value="papers" class="text-xs" data-picker-tab="papers">{{ t("sources.picker.papers") }}</TabsTrigger>
                    <TabsTrigger value="sources" class="text-xs" data-picker-tab="sources">{{ t("sources.picker.sources") }}</TabsTrigger>
                </TabsList>
            </Tabs>
            <span class="min-w-0 flex-1" />
            <TooltipButton variant="ghost" size="icon-xs" :tooltip="t('annotations.common.cancel')" @click="emit('cancel')"><X /></TooltipButton>
        </div>
        <SourcePicker v-if="tab === 'sources'" @attach="(a) => emit('attach', a)" />
        <template v-else>
            <p class="min-w-0 truncate text-xs font-medium">{{ paper ? paperTitle(paper) : t("annotations.claims.pickPaper") }}</p>
            <PaperSearch v-if="!paper" @pick="paper = $event" />
            <template v-else>
                <Input v-model="query" class="h-7 text-xs md:text-xs" :placeholder="t('annotations.search.item')" />
                <p v-if="error" class="text-xs text-destructive">{{ error }}</p>
                <ul class="max-h-56 divide-y divide-border overflow-y-auto rounded-md border">
                    <li v-for="it in items" :key="it.key">
                        <button type="button" class="block w-full px-2 py-1 text-left text-xs hover:bg-accent" @click="emit('pick', paper!, it)">
                            <span class="font-mono text-[11px] text-muted-foreground">{{ it.label || it.key }}</span>
                            <span v-if="it.text" class="line-clamp-2">{{ it.text }}</span>
                        </button>
                    </li>
                </ul>
            </template>
        </template>
    </div>
</template>
