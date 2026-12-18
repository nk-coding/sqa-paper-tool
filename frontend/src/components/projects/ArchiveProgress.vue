<script setup lang="ts">
/** The progress of an export or import job (lib/projectArchive.ts): a thin bar and what it is doing. */
import { computed } from "vue";
import { useI18n } from "vue-i18n";
import { LoaderCircle } from "@lucide/vue";
import { percent, type ArchiveJob } from "@/lib/projectArchive";

const props = defineProps<{ job: ArchiveJob | null; uploading?: boolean }>();
const { t } = useI18n();
const value = computed(() => percent(props.job));
const label = computed(() => {
    if (props.uploading) return t("editor.archive.uploading");
    const stage = props.job?.progress?.stage;
    if (!props.job || props.job.status === "queued") return t("editor.archive.queued");
    return stage === "files" ? t("editor.archive.files") : t("editor.archive.tables");
});
</script>

<template>
    <div class="space-y-1.5" role="status" data-archive-progress>
        <div class="flex items-center gap-2 text-xs text-muted-foreground">
            <LoaderCircle class="size-3.5 animate-spin motion-reduce:animate-none" aria-hidden="true" />
            <span>{{ label }}</span>
            <span v-if="!uploading" class="ml-auto tabular-nums">{{ value }} %</span>
        </div>
        <div class="h-1 overflow-hidden rounded-full bg-muted" aria-hidden="true">
            <div class="h-full rounded-full bg-primary transition-[width]" :style="{ width: `${uploading ? 0 : value}%` }" />
        </div>
    </div>
</template>
