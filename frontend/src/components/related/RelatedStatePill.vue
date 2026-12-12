<script setup lang="ts">
import { computed } from "vue";
import { useI18n } from "vue-i18n";
import { relatedState } from "@/lib/relatedApi";
import type { PaperState } from "@/types";

/** A project paper's state as a pill: ready, processing, missing PDF (the former "wanted"), failed. */
const props = defineProps<{ state: PaperState }>();
const { t } = useI18n();

const s = computed(() => relatedState(props.state));
const TONE = {
    ready: "bg-house-in/15 text-house-in",
    processing: "bg-primary/10 text-primary",
    missing: "bg-accent-amber/15 text-accent-amber",
    failed: "bg-destructive/10 text-destructive",
} as const;
</script>

<template>
    <span class="inline-flex items-center rounded-md px-1.5 py-0.5 text-[11px] font-medium whitespace-nowrap" :class="TONE[s]" :data-state="s">
        {{ t(`library.states.${s}`) }}
    </span>
</template>
