<script setup lang="ts">
/**
 * The body of the evidence dialog's tabs: what can be picked on the left (`list`), what is picked in
 * full size on the right (`preview`), what to do with it below (`actions`). On a phone the two stack.
 */
defineProps<{ hint: string; empty: boolean }>();
</script>

<template>
    <div class="flex min-h-0 flex-1 flex-col gap-3">
        <div class="grid min-h-0 flex-1 grid-cols-[minmax(0,2fr)_minmax(0,5fr)] gap-3 phone:grid-cols-1 phone:grid-rows-2">
            <div class="flex min-h-0 min-w-0 flex-col gap-2"><slot name="list" /></div>
            <div class="flex min-h-0 min-w-0 flex-col overflow-hidden rounded-md border" data-picker-preview>
                <p v-if="empty" class="m-auto p-6 text-center text-sm text-muted-foreground">{{ hint }}</p>
                <slot v-else name="preview" />
            </div>
        </div>
        <div class="flex min-h-7 shrink-0 items-center gap-2"><slot name="actions" /></div>
    </div>
</template>
