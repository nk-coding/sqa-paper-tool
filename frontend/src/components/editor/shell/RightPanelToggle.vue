<script setup lang="ts">
/** Shows/hides the workbench's right side panel (agent chat), with the Chat rail item's icon; mount it at the right end of a top bar. */
import { useI18n } from "vue-i18n";
import { BotMessageSquare } from "@lucide/vue";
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
        <BotMessageSquare class="size-4" />
    </TooltipButton>
</template>
