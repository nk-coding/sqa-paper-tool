<script setup lang="ts">
/**
 * "Show the paper list": brings the collapsed side panel (the project's ONE paper list) back.
 * Icon button for headers; `text` makes it a labelled button (with the paper count) for empty areas.
 * `label` names another list (the Sources panel).
 */
import { computed } from "vue";
import { useI18n } from "vue-i18n";
import { PanelLeftOpen } from "@lucide/vue";
import { Button, TooltipButton } from "@/components/ui/button";
import { useProjectShell } from "@/components/layout/projectShell";

const props = defineProps<{ text?: boolean; count?: number; label?: string }>();
const { t } = useI18n();
const shell = useProjectShell();
const hidden = computed(() => shell?.session.value?.sidePanel.value === false);
const label = computed(() => (props.label ?? t("library.overview.showList")) + (props.count ? ` (${props.count})` : ""));

function show() {
    const session = shell?.session.value;
    if (session) session.sidePanel.value = true;
}
</script>

<template>
    <Button v-if="hidden && text" variant="outline" size="sm" class="h-7 text-xs" data-show-list @click="show">
        <PanelLeftOpen class="size-3.5" />{{ label }}
    </Button>
    <TooltipButton v-else-if="hidden" variant="ghost" size="icon-sm" class="size-7" side="bottom" align="start" :tooltip="label" data-show-list @click="show">
        <PanelLeftOpen class="size-4" />
    </TooltipButton>
</template>
