<script setup lang="ts">
/** The annotated passage, quoted and clamped. */
defineProps<{ text: string; lines?: 1 | 2 | 3 }>();
</script>

<template>
    <p class="border-l-2 border-seam pl-2 text-xs text-muted-foreground italic" :class="lines === 1 ? 'truncate' : lines === 3 ? 'line-clamp-3' : 'line-clamp-2'">
        {{ text }}
    </p>
</template>
