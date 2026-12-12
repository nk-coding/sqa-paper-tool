<script setup lang="ts">
/**
 * One row in the step tree: a fixed-width rail carrying the step icon, with a
 * vertical line through the icon centre connecting consecutive steps.
 * `first`/`last` trim the line; `expanded` lets it run alongside open content.
 * (After mpa-corpus AgentStepRow.)
 */
defineProps<{ first?: boolean; last?: boolean; expanded?: boolean }>();
</script>

<template>
    <div class="relative flex gap-2">
        <div class="relative flex w-5 shrink-0 justify-center">
            <span
                v-if="!(first && last) || expanded"
                class="absolute left-1/2 w-px -translate-x-1/2 bg-border"
                :class="[first ? 'top-[12px]' : 'top-0', last && !expanded ? 'h-[12px]' : 'bottom-0']"
            />
            <span
                class="relative z-10 mt-1 flex h-4 w-3.5 items-center justify-center bg-background text-muted-foreground"
            >
                <slot name="icon" />
            </span>
        </div>
        <div class="min-w-0 flex-1 pb-1.5">
            <slot />
        </div>
    </div>
</template>
