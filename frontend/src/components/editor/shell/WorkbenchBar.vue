<script setup lang="ts">
/**
 * The main area's part of the workbench's top bar (WORKBENCH_BAR): back/forward and the project
 * name while the side panel is collapsed, the view's own controls (slot) and, while the chat panel is closed, its
 * toggle at the right end (with the panel open the toggle sits in the bar above it).
 * A fitting bar (`components/layout/bar`): the view's `BarItem`s go compact or into "…" when the
 * column is narrow, the project name truncates, nothing wraps or spills.
 */
import { ref } from "vue";
import NavHistoryButtons from "@/components/layout/NavHistoryButtons.vue";
import { BarItem, BarMore, useFittingBar } from "@/components/layout/bar";
import { useProjectShell } from "@/components/layout/projectShell";
import ProjectTitle from "./ProjectTitle.vue";
import RightPanelToggle from "./RightPanelToggle.vue";
import { WORKBENCH_BAR } from "./bar";
import { vTitlebarInset } from "@/components/layout/windowControls";

withDefaults(defineProps<{ chatToggle?: boolean }>(), { chatToggle: true });
const shell = useProjectShell();
const bar = ref<HTMLElement | null>(null);
useFittingBar(bar);
</script>

<template>
    <div ref="bar" v-titlebar-inset :class="WORKBENCH_BAR" data-workbench-bar data-fitting-bar>
        <!-- Everything that may shrink sits in one group, so only its truncating items (data-bar-min)
             give way; the group fills the room, "…" and the chat toggle keep the right end. -->
        <div class="flex min-w-0 flex-auto items-center gap-2" data-bar-group>
            <template v-if="shell && !shell.sidePanelShown.value">
                <BarItem :priority="95"><NavHistoryButtons /></BarItem>
                <BarItem :priority="90" :flex="128" class="max-w-[16rem]"><ProjectTitle /></BarItem>
            </template>
            <slot />
        </div>
        <BarMore />
        <BarItem v-if="chatToggle && shell && !shell.rightPanelShown.value" :priority="100"><RightPanelToggle /></BarItem>
    </div>
</template>
