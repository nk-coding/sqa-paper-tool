<script setup lang="ts">
import { computed, type Component } from "vue";
import { useI18n } from "vue-i18n";
import { Circle, CircleCheck, CircleX, History, TriangleAlert, Unlink } from "@lucide/vue";
import { markerLook, type MarkerState } from "@/lib/annotations/review";

/** A claim's review state as a pill: icon (shape) + label + tint, never colour alone. */
const props = defineProps<{ state: MarkerState; compact?: boolean }>();
const { t } = useI18n();
const ICONS: Record<MarkerState, Component> = { unverified: Circle, verified: CircleCheck, rejected: CircleX, changed: History, orphaned: Unlink, disagrees: TriangleAlert };
const icon = computed(() => ICONS[props.state]);
</script>

<template>
    <span class="inline-flex items-center gap-1 rounded-full px-1.5 py-0.5 text-[11px] font-medium whitespace-nowrap" :class="markerLook(state).pill" :data-review-state="state">
        <component :is="icon" class="size-3" aria-hidden="true" />
        <span :class="compact && 'sr-only'">{{ t(`annotations.verification.marker.${state}`) }}</span>
    </span>
</template>
