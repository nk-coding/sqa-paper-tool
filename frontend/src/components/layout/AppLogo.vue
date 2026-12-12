<script setup lang="ts">
/**
 * The app's logo — the one place that draws it (rail, login, guest project bar).
 * The UI shows the mark only, never a product name (decision 2026-12-11): teal-to-blue
 * squircle with LaTeX braces around an anchored point (\cite{•}). Decorative; the
 * surrounding link or heading carries the accessible name.
 */
withDefaults(defineProps<{ size?: number }>(), { size: 24 });
/** public/favicon.svg, relative to index.html's <base> (the app's path prefix, lib/basePath.ts). */
const MARK = "favicon.svg";
</script>

<template>
    <span class="inline-flex shrink-0 items-center gap-2">
        <img :src="MARK" alt="" :width="size" :height="size" :style="{ width: `${size}px`, height: `${size}px` }" />
    </span>
</template>
