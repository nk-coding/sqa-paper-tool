<script setup lang="ts">
import { computed } from "vue";
import { useI18n } from "vue-i18n";
import type { PaperState } from "@/types";

/** A paper's analysis state as a pill (mpa badge rule: radius 6px, tinted). */
const props = defineProps<{ state: PaperState }>();
const { t } = useI18n();

const tone = computed(() => {
    switch (props.state) {
        case "ready": return "bg-house-in/15 text-house-in";
        case "failed": return "bg-destructive/10 text-destructive";
        case "registered": return "bg-accent-amber/15 text-accent-amber";
        default: return "bg-primary/10 text-primary";
    }
});
</script>

<template>
    <span class="inline-flex items-center rounded-md px-1.5 py-0.5 text-[11px] font-medium whitespace-nowrap" :class="tone">
        {{ t(`shell.states.${state}`) }}
    </span>
</template>
