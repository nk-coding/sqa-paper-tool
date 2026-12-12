<script setup lang="ts">
/**
 * Back and forward through the project's navigation history (stores/navHistory.ts), at the left of
 * the project's top bar next to its name, as in VS Code's title bar. Disabled at either end.
 */
import { useI18n } from "vue-i18n";
import { ArrowLeft, ArrowRight } from "@lucide/vue";
import { TooltipButton } from "@/components/ui/button";
import { useNavHistory } from "@/stores/navHistory";
import { NAV_SHORTCUTS } from "./navShortcuts";

const { t } = useI18n();
const nav = useNavHistory();
</script>

<template>
    <div class="flex shrink-0 items-center" data-testid="nav-history">
        <TooltipButton
            variant="ghost"
            size="icon-sm"
            class="size-7"
            side="bottom"
            align="start"
            :disabled="!nav.canBack"
            :tooltip="`${t('shell.navHistory.back')} (${NAV_SHORTCUTS.back})`"
            data-testid="nav-back"
            @click="nav.back()"
        >
            <ArrowLeft class="size-4" />
        </TooltipButton>
        <TooltipButton
            variant="ghost"
            size="icon-sm"
            class="size-7"
            side="bottom"
            align="start"
            :disabled="!nav.canForward"
            :tooltip="`${t('shell.navHistory.forward')} (${NAV_SHORTCUTS.forward})`"
            data-testid="nav-forward"
            @click="nav.forward()"
        >
            <ArrowRight class="size-4" />
        </TooltipButton>
    </div>
</template>
