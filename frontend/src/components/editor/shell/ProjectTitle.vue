<script setup lang="ts">
/**
 * The project's name at the left end of the workbench's top bar (above the side panel, or at the
 * start of the main bar while the side panel is collapsed). Members open the project settings
 * with it; a long name is truncated and shown whole in the tooltip.
 */
import { computed } from "vue";
import { useI18n } from "vue-i18n";
import { RouterLink, useRoute } from "vue-router";
import { TooltipHint } from "@/components/ui/tooltip";
import { useProjectShell } from "@/components/layout/projectShell";
import { PROJECT_SETTINGS_QUERY, withDialog } from "@/components/settings/dialogQuery";

defineOptions({ inheritAttrs: false });
const { t } = useI18n();
const route = useRoute();
const shell = useProjectShell();
const title = computed(() => shell?.project.value?.title ?? "");
const settings = computed(() => ({ query: withDialog(route.query, PROJECT_SETTINGS_QUERY, "general") }));
const LOOK = "min-w-0 truncate px-2 text-sm font-semibold";
</script>

<template>
    <TooltipHint v-if="title" :text="shell?.guest ? title : t('shell.project.titleHint', { title })" side="bottom" align="start">
        <span v-if="shell?.guest" v-bind="$attrs" :class="LOOK" data-project-title>{{ title }}</span>
        <RouterLink
            v-else
            v-bind="$attrs"
            :to="settings"
            replace
            :class="[LOOK, 'rounded-md py-1 outline-none hover:bg-accent focus-visible:ring-3 focus-visible:ring-ring/50']"
            data-project-title
        >
            {{ title }}
        </RouterLink>
    </TooltipHint>
</template>
