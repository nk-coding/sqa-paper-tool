<script setup lang="ts">
import { useI18n } from "vue-i18n";
import type { GroupProgress } from "@/lib/annotations/types";

/** "verified / total" of a group as a pill; the full sentence for screen readers. */
defineProps<{ progress: GroupProgress }>();
const { t } = useI18n();
</script>

<template>
    <span class="inline-flex items-center rounded-full bg-muted px-1.5 py-0.5 text-[11px] font-medium text-muted-foreground tabular-nums whitespace-nowrap" data-group-progress>
        <span aria-hidden="true">{{ progress.verified }}/{{ progress.total }}</span>
        <span class="sr-only">{{ t("annotations.groups.progress", { done: progress.verified, total: progress.total }) }}</span>
    </span>
</template>
