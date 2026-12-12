<script setup lang="ts">
/**
 * The mark at the top of both rails: 40 px wide like every rail item, as tall as the top bar
 * (TOP_BAR, 36 px; the same 4 px gap below), the 28 px logo centred — so the logo, the page or
 * project title and the bar share one centre line and the first item starts with the sheets;
 * linking to the project list (with its name as the tooltip) — for share-link guests just the mark.
 */
import { useI18n } from "vue-i18n";
import { RouterLink } from "vue-router";
import { TooltipHint } from "@/components/ui/tooltip";
import AppLogo from "./AppLogo.vue";
import { PROJECTS_AREA } from "./nav";

defineProps<{ link: boolean }>();
const { t } = useI18n();
const box = "mx-auto flex h-9 w-10 shrink-0 items-center justify-center rounded-md";
</script>

<template>
    <TooltipHint v-if="link" :text="t(PROJECTS_AREA.label)" side="right">
        <RouterLink
            :to="{ name: PROJECTS_AREA.route }"
            :aria-label="t(PROJECTS_AREA.label)"
            :class="[box, 'outline-none focus-visible:ring-3 focus-visible:ring-ring/50']"
            data-testid="rail-logo"
        >
            <AppLogo :size="28" />
        </RouterLink>
    </TooltipHint>
    <span v-else :class="box" data-testid="rail-logo"><AppLogo :size="28" /></span>
</template>
