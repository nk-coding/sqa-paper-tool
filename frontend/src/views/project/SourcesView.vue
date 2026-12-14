<script setup lang="ts">
/** The Sources section without a source chosen: what sources are and where to start (the panel lists them). */
import { useI18n } from "vue-i18n";
import { Paperclip } from "@lucide/vue";
import WorkbenchBar from "@/components/editor/shell/WorkbenchBar.vue";
import ShowListButton from "@/components/related/ShowListButton.vue";
import { useSources } from "@/components/sources/context";

const { t } = useI18n();
const { ctx, store } = useSources();
</script>

<template>
    <div class="flex h-full min-h-0 w-full flex-col" data-sources-view>
        <WorkbenchBar>
            <ShowListButton :label="t('sources.showList')" />
            <span class="text-sm font-medium">{{ t("shell.project.sources") }}</span>
        </WorkbenchBar>
        <div class="sheet flex flex-1 flex-col items-center justify-center gap-3 p-6 text-center text-sm text-muted-foreground">
            <Paperclip class="size-6" aria-hidden="true" />
            <p class="max-w-md">{{ ctx.canEdit.value ? t("sources.overview.intro") : t("sources.overview.introReadOnly") }}</p>
            <ShowListButton text :label="t('sources.showList')" :count="store.sources.length" />
        </div>
    </div>
</template>
