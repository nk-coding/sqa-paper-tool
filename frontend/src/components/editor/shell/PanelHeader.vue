<script setup lang="ts">
/**
 * The band on top of a side panel of the project rail: its title, its actions, collapse. A fitting
 * bar (`components/layout/bar`): in a narrow panel the title truncates and the actions (`BarAction`,
 * `BarItem`) go into "…"; collapse stays.
 */
import { ref } from "vue";
import { useI18n } from "vue-i18n";
import { PanelLeftClose } from "@lucide/vue";
import { TooltipButton } from "@/components/ui/button";
import { BarItem, BarMore, useFittingBar } from "@/components/layout/bar";
import { useSession } from "./inject";

defineProps<{ title: string }>();
const { t } = useI18n();
const session = useSession();
const bar = ref<HTMLElement | null>(null);
useFittingBar(bar);
</script>

<template>
    <div ref="bar" class="flex h-10 shrink-0 items-center gap-0.5 bg-panel-header pr-1.5 pl-3 whitespace-nowrap" data-panel-header data-fitting-bar>
        <BarItem :priority="90" :flex="48" class="flex-1"><h2 class="min-w-0 truncate text-xs font-medium">{{ title }}</h2></BarItem>
        <slot />
        <BarMore />
        <BarItem :priority="100">
            <TooltipButton variant="ghost" size="icon-sm" side="bottom" align="end" :tooltip="t('editor.side.collapse')" @click="session.sidePanel.value = false">
                <PanelLeftClose class="size-4" />
            </TooltipButton>
        </BarItem>
    </div>
</template>
