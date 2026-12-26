<script setup lang="ts">
/**
 * A source by its short name, where it is from (`detail`: repository, folder) muted behind it in brackets.
 * Truncated as one line, so the name is what stays readable.
 */
defineProps<{ source: { name: string; detail?: string } }>();
</script>

<template>
    <span class="block truncate">{{ source.name }}<span v-if="source.detail" class="font-normal text-muted-foreground" data-source-detail>{{ ` (${source.detail})` }}</span></span>
</template>
