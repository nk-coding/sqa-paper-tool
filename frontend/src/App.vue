<script setup lang="ts">
import { computed } from "vue";
import { RouterView, useRoute } from "vue-router";
import AppRail from "@/components/layout/AppRail.vue";
import SettingsDialog from "@/components/settings/SettingsDialog.vue";
import { ScrollThumbLayer } from "@/components/ui/scroll-area";
import { TooltipProvider } from "@/components/ui/tooltip";
import { useAuthStore } from "@/stores/auth";
import { useSettingsStore } from "@/stores/settings";
import { SHELL_PAD } from "@/components/layout/topBar";
import { useViewport } from "@/lib/viewport";

// Instantiating the settings store applies the persisted theme and language before anything renders.
useSettingsStore();
const route = useRoute();
const auth = useAuthStore();
const { phone } = useViewport();
/**
 * The app rail is for signed-in routes outside a project: not on /login, not on a guest's share
 * link (both `public`), not inside a project, whose shell draws its own activity bar, and not in a
 * window of its own (the manuscript PDF), which is only its content. Not on a phone either: the
 * mobile shell has no rail (ADR 7).
 */
const rail = computed(() => !!auth.me && !phone.value && route.matched.length > 0 && !route.meta.public && !route.meta.shell && !route.meta.detached);
</script>

<template>
    <!-- A hint opens on hover, a long press or KEYBOARD focus only: focus a dialog gives back to its
         trigger, or a tap's late focus on a phone, would open it with nothing to close it (TooltipTrigger). -->
    <TooltipProvider :delay-duration="300" ignore-non-keyboard-focus>
        <!-- `relative overflow-clip`: the app is one window high and the page itself never scrolls. An
             absolutely placed element with no positioned ancestor (an `sr-only` label in a list row)
             escapes every `overflow-hidden` box on its way up; without a clipping containing block here
             it stretched the document and left a blank area to scroll to below a short window. -->
        <div class="relative flex h-dvh w-full overflow-clip bg-desk" data-app-root>
            <AppRail v-if="rail" />
            <main class="flex min-w-0 flex-1 flex-col" :class="route.meta.shell || route.meta.detached ? '' : rail ? SHELL_PAD : phone ? 'px-1.5 pb-1.5' : 'p-1.5'">
                <RouterView />
            </main>
        </div>
        <!-- The global settings, over whatever page is shown (`?settings=<section>`, dialogQuery.ts). -->
        <SettingsDialog v-if="route.matched.length > 0 && route.name !== 'login'" />
        <!-- The app's scrollbar for every box that is not a ScrollArea (see the component). -->
        <ScrollThumbLayer />
    </TooltipProvider>
</template>
