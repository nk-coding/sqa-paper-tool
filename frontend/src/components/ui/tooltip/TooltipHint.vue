<script setup lang="ts">
import Tooltip from "./Tooltip.vue";
import TooltipContent from "./TooltipContent.vue";
import TooltipTrigger from "./TooltipTrigger.vue";

/**
 * The app's tooltip for anything that is not a Button: a truncated label, a
 * badge, a timestamp, a plain element. {@link TooltipButton} does the same for
 * controls; between them there is no reason left to write a native `title`.
 *
 * Native tooltips are out (2026-08-05). They appear on the browser's schedule
 * instead of ours, cannot be styled, never show on touch, and sit in a
 * different place with different type — a UI where half the hints look one way
 * and half the other reads as half-finished.
 *
 * An empty `text` renders the slot bare, so a conditional hint does not force a
 * `v-if` around the markup it belongs to.
 */
withDefaults(
    defineProps<{
        text?: string | null;
        side?: "top" | "right" | "bottom" | "left";
        align?: "start" | "center" | "end";
    }>(),
    { text: "", side: "top", align: "center" },
);
</script>

<template>
    <Tooltip v-if="text">
        <TooltipTrigger as-child>
            <slot />
        </TooltipTrigger>
        <!-- Long hints are common here (filenames, error messages) — wrap them
             instead of letting one line run off the viewport. -->
        <TooltipContent :side="side" :align="align" class="max-w-xs break-words">
            {{ text }}
        </TooltipContent>
    </Tooltip>
    <slot v-else />
</template>
