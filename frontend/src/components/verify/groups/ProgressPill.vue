<script setup lang="ts">
import { useI18n } from "vue-i18n";
import type { GroupProgress } from "@/lib/annotations/types";

/** "verified / total" of a group as a pill; the full sentence for screen readers. Its tone comes from the
 *  foreground, so it reads on the sheet, in dialogs and on the panel-header band of a queue header row. */
defineProps<{ progress: GroupProgress }>();
const { t } = useI18n();
</script>

<template>
    <span class="inline-flex items-center rounded-full bg-foreground/8 px-1.5 py-0.5 text-[11px] font-medium text-foreground/80 tabular-nums whitespace-nowrap" data-group-progress>
        <span aria-hidden="true">{{ progress.verified }}/{{ progress.total }}</span>
        <span class="sr-only">{{ t("annotations.groups.progress", { done: progress.verified, total: progress.total }) }}</span>
    </span>
</template>
