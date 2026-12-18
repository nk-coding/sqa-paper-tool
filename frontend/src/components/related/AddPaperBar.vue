<script setup lang="ts">
/**
 * "Add paper" on top of the side-panel list: one field for a DOI, arXiv id, URL
 * or title (a title is looked up in the metadata services), a PDF picker and the
 * BibTeX import. PDFs can also be dropped anywhere on the panel.
 */
import { ref } from "vue";
import { useI18n } from "vue-i18n";
import { FileInput, FileUp, Plus } from "@lucide/vue";
import { TooltipButton } from "@/components/ui/button";
import { Input } from "@/components/ui/input";

defineProps<{ busy?: boolean }>();
const emit = defineEmits<{ add: [text: string, done: (ok: boolean) => void]; files: [files: File[]]; bibtex: [] }>();
const { t } = useI18n();

const text = ref("");
const picker = ref<HTMLInputElement | null>(null);

function submit() {
    if (!text.value.trim()) return;
    emit("add", text.value, (ok) => {
        if (ok) text.value = "";
    });
}
function picked(e: Event) {
    const el = e.target as HTMLInputElement;
    const files = [...(el.files ?? [])];
    el.value = "";
    if (files.length) emit("files", files);
}
</script>

<template>
    <form class="flex items-center gap-1 phone:gap-3" data-add-paper @submit.prevent="submit">
        <Input
            v-model="text"
            :placeholder="t('library.sidebar.add')"
            :aria-label="t('library.add.placeholder')"
            :disabled="busy"
            class="h-7 min-w-0 flex-1 text-xs md:text-xs"
        />
        <TooltipButton type="submit" size="icon-sm" variant="outline" :tooltip="t('library.add.action')" :disabled="busy || !text.trim()">
            <Plus class="size-4" />
        </TooltipButton>
        <TooltipButton type="button" size="icon-sm" variant="outline" :tooltip="t('library.add.pdf')" :disabled="busy" @click="picker?.click()">
            <FileUp class="size-4" />
        </TooltipButton>
        <TooltipButton type="button" size="icon-sm" variant="outline" :tooltip="t('library.add.bibtex')" :disabled="busy" @click="emit('bibtex')">
            <FileInput class="size-4" />
        </TooltipButton>
        <input ref="picker" type="file" accept="application/pdf,.pdf" multiple class="hidden" @change="picked" />
    </form>
</template>
