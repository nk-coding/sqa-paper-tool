<script setup lang="ts">
/**
 * A control's name on a phone (ADR 7 §2): where the desktop shows a tooltip on hover or focus, the
 * mobile shell shows the same reka tooltip on a long press (useLongPress.ts) and hides it a moment
 * after, or at the next touch. The slot is the control (one element); `text` is also its name for
 * screen readers, which the control carries as its aria-label.
 */
import { computed, onBeforeUnmount, ref } from "vue";
import { useEventListener } from "@vueuse/core";
import { Tooltip, TooltipContent, TooltipTrigger } from "@/components/ui/tooltip";
import { useLongPress } from "./useLongPress";

const props = withDefaults(defineProps<{ text: string; side?: "top" | "bottom" }>(), { side: "top" });
/** How long the name stays after the press (ms). */
const SHOWN_MS = 1500;

const trigger = ref<{ $el: HTMLElement } | null>(null);
const open = ref(false);
let timer: ReturnType<typeof setTimeout> | null = null;

function hide() {
    if (timer) clearTimeout(timer);
    timer = null;
    open.value = false;
}

useLongPress(computed(() => trigger.value?.$el), () => {
    open.value = true;
    if (timer) clearTimeout(timer);
    timer = setTimeout(hide, SHOWN_MS);
});
useEventListener(document, "pointerdown", () => open.value && hide(), { passive: true });
onBeforeUnmount(hide);
</script>

<template>
    <!-- Controlled: only the long press opens it (no hover on a phone), the timer closes it. -->
    <Tooltip :open="open">
        <TooltipTrigger ref="trigger" as-child>
            <slot />
        </TooltipTrigger>
        <TooltipContent :side="props.side" data-touch-hint>{{ text }}</TooltipContent>
    </Tooltip>
</template>
