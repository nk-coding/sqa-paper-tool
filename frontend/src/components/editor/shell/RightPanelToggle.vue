<script setup lang="ts">
/** Shows/hides the workbench's right side panel (agent chat); mount it at the right end of a top bar. */
import { useI18n } from "vue-i18n";
import { MessageSquareText } from "@lucide/vue";
import { TooltipButton } from "@/components/ui/button";
import { useRightPanel } from "./rightPanel";

const { t } = useI18n();
const panel = useRightPanel();
</script>

<template>
    <TooltipButton
        variant="ghost"
        size="icon-sm"
        class="size-7"
        side="bottom"
        align="end"
        :class="panel.open.value && 'bg-accent text-accent-foreground'"
        :aria-pressed="panel.open.value"
        :tooltip="panel.open.value ? t('editor.rightPanel.hide') : t('editor.rightPanel.show')"
        data-testid="right-panel-toggle"
        @click="panel.toggle()"
    >
        <MessageSquareText class="size-4" />
    </TooltipButton>
</template>
