<script setup lang="ts">
import { useI18n } from "vue-i18n";
import { Layers } from "@lucide/vue";

/** A claim's validation group as a pill (name; "Ungrouped" muted when `name` is null). */
defineProps<{ name: string | null }>();
const { t } = useI18n();
</script>

<template>
    <span
        class="inline-flex max-w-40 min-w-0 items-center gap-1 rounded-full px-1.5 py-0.5 text-[11px] font-medium whitespace-nowrap"
        :class="name ? 'bg-accent-blue/10 text-accent-blue' : 'bg-muted text-muted-foreground'"
        data-group-pill
    >
        <Layers class="size-3 shrink-0" aria-hidden="true" />
        <span class="truncate">{{ name ?? t("annotations.groups.ungrouped") }}</span>
    </span>
</template>
