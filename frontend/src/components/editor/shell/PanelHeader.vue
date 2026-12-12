<script setup lang="ts">
/** The band on top of a side panel of the project rail: its title, its actions, collapse. */
import { useI18n } from "vue-i18n";
import { PanelLeftClose } from "@lucide/vue";
import { TooltipButton } from "@/components/ui/button";
import { useSession } from "./inject";

defineProps<{ title: string }>();
const { t } = useI18n();
const session = useSession();
</script>

<template>
    <div class="flex h-10 shrink-0 items-center gap-0.5 bg-panel-header pr-1.5 pl-3">
        <h2 class="min-w-0 flex-1 truncate text-xs font-medium">{{ title }}</h2>
        <slot />
        <TooltipButton variant="ghost" size="icon-sm" side="bottom" align="end" :tooltip="t('editor.side.collapse')" @click="session.sidePanel.value = false">
            <PanelLeftClose class="size-4" />
        </TooltipButton>
    </div>
</template>
