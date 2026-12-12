<script setup lang="ts">
/** A paper's meta line ("Vaswani & Shazeer · 2017 · vaswani2017"): empty parts drop out, no stray separators. */
defineProps<{ parts: ({ text: string | number | null | undefined; mono?: boolean } | null | false)[] }>();
</script>

<template>
    <template v-for="(p, i) in parts.filter((x): x is { text: string | number; mono?: boolean } => !!x && x.text !== '' && x.text != null)" :key="i">
        <template v-if="i"> · </template><span :class="p.mono && 'font-mono'">{{ p.text }}</span>
    </template>
</template>
