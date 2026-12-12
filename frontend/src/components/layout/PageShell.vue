<script setup lang="ts">
/**
 * A full-page route: chrome on the desk (`header` slot, normally an
 * {@link AppHeader}), content on ONE sheet (default slot). A route whose body
 * is several sheets (the project page) lays its own sheets on the desk instead.
 */
</script>

<template>
    <div class="flex h-full min-h-0 w-full flex-col">
        <slot name="header" />
        <div class="sheet flex min-h-0 w-full flex-1 flex-col">
            <slot />
        </div>
    </div>
</template>
