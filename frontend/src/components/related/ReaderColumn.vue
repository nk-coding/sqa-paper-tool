<script setup lang="ts">
/**
 * The reader column of the chat and report workbenches: one cited paper's PDF
 * (the pdf store's focus jumps to the cited item). The title opens the full
 * reader of the project (Related work › paper).
 */
import { computed } from "vue";
import { useI18n } from "vue-i18n";
import { RouterLink } from "vue-router";
import { X } from "@lucide/vue";
import { TooltipButton } from "@/components/ui/button";
import PaperPdf from "@/components/related/citations/PaperPdf.vue";
import { versionedUrl } from "@/components/pdf/upload";
import { paperTitle } from "@/lib/paper";
import type { ProjectPaper } from "@/types";
import { useRelated } from "./context";

const props = defineProps<{ paper: ProjectPaper }>();
const emit = defineEmits<{ close: [] }>();
const { t } = useI18n();
const ctx = useRelated();

const url = computed(() => {
    const api = ctx.api.value;
    return api && props.paper.current_file_id ? versionedUrl(api.pdfUrl(props.paper.id), props.paper.current_file_id) : null;
});
</script>

<template>
    <div class="flex h-10 shrink-0 items-center gap-2 bg-panel-header px-3">
        <RouterLink :to="ctx.to('paper', { paperId: paper.id })" class="min-w-0 flex-1 truncate text-xs font-medium hover:underline">
            {{ paperTitle(paper) }}
        </RouterLink>
        <TooltipButton variant="ghost" size="icon-sm" :tooltip="t('shell.common.close')" @click="emit('close')">
            <X class="size-3.5" />
        </TooltipButton>
    </div>
    <PaperPdf v-if="url" :paper-id="paper.id" :label="paper.ref" :url="url" :active="true" />
    <p v-else class="p-4 text-xs text-muted-foreground">{{ t("chat.noPdf") }}</p>
</template>
