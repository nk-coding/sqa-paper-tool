<script setup lang="ts">
/**
 * The tap equivalent of a list row's hover actions on a phone (ADR 7 §2): a "…" button at the row's
 * end, and a long press on the row, show the row's own `[data-row-actions]` (the same buttons the
 * desktop shows on hover, index.css `[data-actions-open]`) until the next touch elsewhere. Renders
 * nothing off a phone. Place it inside the row (`[data-row]`).
 */
import { computed, ref } from "vue";
import { useI18n } from "vue-i18n";
import { useEventListener } from "@vueuse/core";
import { Ellipsis } from "@lucide/vue";
import { TooltipButton } from "@/components/ui/button";
import { useLongPress } from "@/lib/longPress";
import { useViewport } from "@/lib/viewport";

const { t } = useI18n();
const { phone } = useViewport();
const anchor = ref<HTMLElement | null>(null);
const row = computed(() => (phone.value ? anchor.value?.closest<HTMLElement>("[data-row]") ?? null : null));

function show(on: boolean) {
    row.value?.toggleAttribute("data-actions-open", on);
}
useLongPress(row, () => show(true));
useEventListener(document, "pointerdown", (e: PointerEvent) => {
    if (row.value?.hasAttribute("data-actions-open") && !row.value.contains(e.target as Node)) show(false);
}, { passive: true });
</script>

<template>
    <span v-if="phone" ref="anchor" class="relative z-10 shrink-0">
        <TooltipButton variant="ghost" size="icon-xs" :tooltip="t('mobile.rowActions')" data-row-actions-toggle @click="show(true)">
            <Ellipsis class="size-4" />
        </TooltipButton>
    </span>
</template>
