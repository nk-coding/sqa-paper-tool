<script setup lang="ts">
/**
 * The main area's part of the workbench's top bar (WORKBENCH_BAR): back/forward and the project
 * name while the side panel is collapsed, the view's own controls (slot) and, while the chat panel is closed, its
 * toggle at the right end (with the panel open the toggle sits in the bar above it).
 */
import NavHistoryButtons from "@/components/layout/NavHistoryButtons.vue";
import { useProjectShell } from "@/components/layout/projectShell";
import ProjectTitle from "./ProjectTitle.vue";
import RightPanelToggle from "./RightPanelToggle.vue";
import { WORKBENCH_BAR } from "./bar";
import { vTitlebarInset } from "@/components/layout/windowControls";

withDefaults(defineProps<{ chatToggle?: boolean }>(), { chatToggle: true });
const shell = useProjectShell();
</script>

<template>
    <div v-titlebar-inset :class="WORKBENCH_BAR" data-workbench-bar>
        <template v-if="shell && !shell.sidePanelShown.value">
            <NavHistoryButtons />
            <ProjectTitle class="max-w-[16rem] shrink-0" />
        </template>
        <div class="flex min-w-0 flex-1 items-center gap-2">
            <slot />
        </div>
        <RightPanelToggle v-if="chatToggle && shell && !shell.rightPanelShown.value" class="shrink-0" />
    </div>
</template>
