<script setup lang="ts">
/**
 * Add evidence to a claim by hand, in a dialog that takes most of the window (a side panel is too narrow
 * to read a page or select lines in): from a paper of the project (`PaperPicker`) or from a project source,
 * opened in its viewer to select a span (`SourcePicker`), as pill tabs *Papers | Sources* (ADR 2 §11).
 * The claim's sentence stays in view above.
 */
import { ref } from "vue";
import { useI18n } from "vue-i18n";
import SourcePicker from "@/components/sources/SourcePicker.vue";
import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { Tabs, TabsList, TabsTrigger } from "@/components/ui/tabs";
import PaperPicker from "./PaperPicker.vue";

defineProps<{ quote: string; citeKeys?: readonly string[] }>();
/** A paper item, or a source span (`paperRef` = its address, `itemKey` empty). */
const emit = defineEmits<{ add: [paperRef: string, itemKey: string] }>();
const open = defineModel<boolean>("open", { required: true });
const tab = ref<"papers" | "sources">("papers");
const { t } = useI18n();

function add(paperRef: string, itemKey = "") {
    open.value = false;
    emit("add", paperRef, itemKey);
}
/** The search field takes the focus, not the first tab. */
function focusSearch(e: Event) {
    const field = (e.target as HTMLElement | null)?.querySelector<HTMLElement>("[data-picker-search]");
    if (!field) return;
    e.preventDefault();
    field.focus();
}
</script>

<template>
    <Dialog v-model:open="open">
        <DialogContent class="flex h-[88vh] flex-col gap-3 overflow-hidden sm:max-w-[min(80rem,calc(100%-2rem))] phone:p-4" data-evidence-dialog @open-auto-focus="focusSearch">
            <DialogHeader class="shrink-0">
                <DialogTitle>{{ t("annotations.picker.title") }}</DialogTitle>
                <DialogDescription class="line-clamp-2" data-evidence-quote>{{ quote }}</DialogDescription>
            </DialogHeader>
            <Tabs v-model="tab" class="shrink-0">
                <TabsList>
                    <TabsTrigger value="papers" data-picker-tab="papers">{{ t("sources.picker.papers") }}</TabsTrigger>
                    <TabsTrigger value="sources" data-picker-tab="sources">{{ t("sources.picker.sources") }}</TabsTrigger>
                </TabsList>
            </Tabs>
            <PaperPicker v-if="tab === 'papers'" :cite-keys="citeKeys ?? []" @add="add" />
            <SourcePicker v-else @attach="add" />
        </DialogContent>
    </Dialog>
</template>
