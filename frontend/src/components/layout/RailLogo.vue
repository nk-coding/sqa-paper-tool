<script setup lang="ts">
/**
 * The mark at the top of both rails: 40 px wide like every rail item, as tall as the top bar
 * (TOP_BAR, 36 px; the same 4 px gap below), the 28 px logo centred — so the logo, the page or
 * project title and the bar share one centre line and the first item starts with the sheets;
 * linking to the project list (with its name as the tooltip) — for share-link guests just the mark.
 * In the installed app with macOS's window buttons in the top row the cell stays (a drag area under
 * the buttons) and the logo moves right of them (windowControls.ts).
 */
import { useI18n } from "vue-i18n";
import { RouterLink } from "vue-router";
import { TooltipHint } from "@/components/ui/tooltip";
import AppLogo from "./AppLogo.vue";
import { PROJECTS_AREA } from "./nav";
import { useLogoShift } from "./windowControls";

defineProps<{ link: boolean }>();
const { t } = useI18n();
const box = "flex h-full w-10 items-center justify-center rounded-md";
const shift = useLogoShift();
</script>

<template>
    <div class="titlebar-drag mx-auto h-[var(--top-row)] w-10 shrink-0">
        <TooltipHint v-if="link" :text="t(PROJECTS_AREA.label)" side="right">
            <RouterLink
                :to="{ name: PROJECTS_AREA.route }"
                :aria-label="t(PROJECTS_AREA.label)"
                :class="[box, 'relative z-10 outline-none focus-visible:ring-3 focus-visible:ring-ring/50']"
                :style="shift"
                data-testid="rail-logo"
            >
                <AppLogo :size="28" />
            </RouterLink>
        </TooltipHint>
        <span v-else :class="[box, 'relative z-10']" :style="shift" data-testid="rail-logo"><AppLogo :size="28" /></span>
    </div>
</template>
