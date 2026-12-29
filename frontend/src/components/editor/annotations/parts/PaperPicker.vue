<script setup lang="ts">
/**
 * The *Papers* tab of the evidence dialog: the project's papers (those the claim cites first), then the
 * chosen paper's items (its sentences by search; without a query its figures and tables) beside its PDF,
 * where the chosen item is marked. Only analysed papers have items.
 */
import { computed, nextTick, ref, watch } from "vue";
import { useI18n } from "vue-i18n";
import { watchDebounced } from "@vueuse/core";
import { ArrowLeft, Paperclip } from "@lucide/vue";
import CiteLabel from "@/components/common/CiteLabel.vue";
import PickerPanes from "@/components/common/PickerPanes.vue";
import PdfViewer from "@/components/pdf/PdfViewer.vue";
import { versionedUrl } from "@/components/pdf/upload";
import RelatedStatePill from "@/components/related/RelatedStatePill.vue";
import { useRelatedPapers } from "@/components/related/useRelatedPapers";
import { Button, TooltipButton } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { errorText } from "@/lib/api";
import { authorShort, paperTitle } from "@/lib/paper";
import { useRowListKeys } from "@/lib/rowList";
import { usePdfStore } from "@/stores/pdf";
import type { Item, ProjectPaper } from "@/types";

const props = defineProps<{ citeKeys: readonly string[] }>();
const emit = defineEmits<{ add: [paperRef: string, itemKey: string] }>();
const { t } = useI18n();
const { ctx, store } = useRelatedPapers();
const pdf = usePdfStore();

const filter = ref("");
const query = ref("");
const paper = ref<ProjectPaper | null>(null);
const items = ref<Item[]>([]);
const item = ref<Item | null>(null);
const loading = ref(false);
const error = ref<string | null>(null);
const panes = ref<InstanceType<typeof PickerPanes> | null>(null);
const paperList = ref<HTMLElement | null>(null);
const itemList = ref<HTMLElement | null>(null);
useRowListKeys(paperList);
useRowListKeys(itemList);

const cited = (p: ProjectPaper) => !!p.key && props.citeKeys.includes(p.key);
const papers = computed(() => {
    const needle = filter.value.trim().toLowerCase();
    const found = store.papers.filter((p) =>
        !needle || [p.title, p.ref, p.key, ...p.authors.map((a) => a.name)].some((x) => x?.toLowerCase().includes(needle)));
    return [...found.filter(cited), ...found.filter((p) => !cited(p))];
});
/** Its own document key: a jump here leaves a PDF of the same paper behind the dialog where it is. */
const viewerKey = computed(() => `evidence:${paper.value?.id}`);
const url = computed(() =>
    (paper.value && ctx.api.value ? versionedUrl(ctx.api.value.pdfUrl(paper.value.id), paper.value.current_file_id) : null));

let latest = 0;
async function load() {
    const [p, api, run] = [paper.value, ctx.api.value, ++latest];
    if (!p || !api) return;
    loading.value = true;
    try {
        const q = query.value.trim();
        const found = q ? await api.search(p.id, q) : await api.structure(p.id).then((s) => [...s.figures, ...s.tables]);
        if (run !== latest) return; // another paper or query meanwhile
        items.value = found;
        error.value = null;
    } catch (err) {
        if (run === latest) error.value = errorText(err);
    } finally {
        if (run === latest) loading.value = false;
    }
}
watch(paper, () => {
    [query.value, items.value, item.value, error.value] = ["", [], null, null];
    void load();
    // The row that was clicked is gone: the other step's search field takes the focus.
    void nextTick(() => panes.value?.$el.querySelector("[data-picker-search]")?.focus());
});
watchDebounced(query, load, { debounce: 200 });

function choose(it: Item) {
    item.value = it;
    if (it.locator) pdf.openAt(viewerKey.value, it.locator.page, { rects: it.locator.rects, quote: it.text ?? undefined });
}
function add() {
    if (paper.value && item.value) emit("add", paper.value.ref, item.value.key);
}
</script>

<template>
    <PickerPanes ref="panes" :empty="!paper" :hint="t('annotations.picker.paperHint')" data-paper-picker>
        <template #list>
            <template v-if="!paper">
                <Input v-model="filter" class="h-8 shrink-0 text-xs md:text-xs" :placeholder="t('annotations.search.paper')" :aria-label="t('annotations.search.paper')" data-picker-search />
                <p v-if="!papers.length" class="px-1 text-xs text-muted-foreground">{{ store.papers.length ? t("annotations.picker.noMatch") : t("annotations.picker.noPapers") }}</p>
                <ul v-else ref="paperList" class="min-h-0 divide-y divide-border overflow-y-auto rounded-md border">
                    <li v-for="p in papers" :key="p.id">
                        <button
                            type="button"
                            class="row-focus block w-full px-2.5 py-1.5 text-left text-xs hover:bg-accent disabled:opacity-60 disabled:hover:bg-transparent"
                            :disabled="p.state !== 'ready'"
                            data-row
                            :data-pick-paper="p.id"
                            @click="paper = p"
                        >
                            <span class="line-clamp-2">{{ paperTitle(p) }}</span>
                            <span class="mt-0.5 flex min-w-0 items-center gap-1.5 text-[11px] text-muted-foreground">
                                <CiteLabel :paper-id="p.id" />
                                <span class="truncate">{{ [authorShort(p.authors), p.year].filter(Boolean).join(" · ") || p.ref }}</span>
                                <RelatedStatePill v-if="p.state !== 'ready'" class="ml-auto shrink-0" :state="p.state" />
                            </span>
                        </button>
                    </li>
                </ul>
            </template>
            <template v-else>
                <div class="flex shrink-0 items-center gap-1">
                    <TooltipButton variant="ghost" size="icon-xs" :tooltip="t('annotations.picker.back')" data-picker-back @click="paper = null"><ArrowLeft /></TooltipButton>
                    <p class="min-w-0 truncate text-xs font-medium">{{ paperTitle(paper) }}</p>
                </div>
                <Input v-model="query" class="h-8 shrink-0 text-xs md:text-xs" :placeholder="t('annotations.search.item')" :aria-label="t('annotations.search.item')" data-picker-search />
                <p v-if="error" class="text-xs text-destructive">{{ error }}</p>
                <p v-else-if="!items.length" class="px-1 text-xs text-muted-foreground">{{ loading ? t("shell.common.loading") : query.trim() ? t("annotations.picker.noItems") : t("annotations.picker.noFigures") }}</p>
                <ul v-else ref="itemList" class="min-h-0 divide-y divide-border overflow-y-auto rounded-md border">
                    <li v-for="it in items" :key="it.key">
                        <button
                            type="button"
                            class="row-focus block w-full px-2.5 py-1.5 text-left text-xs hover:bg-accent"
                            :class="it.key === item?.key && 'bg-accent'"
                            :aria-current="it.key === item?.key"
                            data-row
                            :data-pick-item="it.key"
                            @click="choose(it)"
                            @dblclick="add"
                        >
                            <span class="font-mono text-[11px] text-muted-foreground">{{ it.label || it.key }}<template v-if="it.locator"> · {{ t("annotations.picker.page", { n: it.locator.page }) }}</template></span>
                            <span v-if="it.text" class="line-clamp-4">{{ it.text }}</span>
                        </button>
                    </li>
                </ul>
            </template>
        </template>
        <template #preview>
            <PdfViewer v-if="paper && url" :key="paper.id" :kind="viewerKey" :label="paper.ref" :url="url" :active="true" />
        </template>
        <template #actions>
            <p class="min-w-0 flex-1 truncate text-xs text-muted-foreground phone:basis-full">{{ item ? (item.text || item.label || item.key) : paper ? t("annotations.picker.itemHint") : "" }}</p>
            <Button size="sm" :disabled="!item" data-pick-attach @click="add"><Paperclip />{{ t("annotations.claims.addEvidence") }}</Button>
        </template>
    </PickerPanes>
</template>
