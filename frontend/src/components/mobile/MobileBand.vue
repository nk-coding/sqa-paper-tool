<script setup lang="ts">
/**
 * A band of compact controls on a phone screen (ADR 7 §2): 44 px high on the panel-header colour, the
 * controls in it drawn small (a 28 px switch, 28–32 px buttons) with their 44 px tap targets reaching up
 * and down to the band's edges (the `.phone` hit area, index.css). The paper reader's Text | PDF bar, the
 * claim's Claim · Evidence · PDF, the Review filter and the Verify queue's filter sit in one.
 */
</script>

<template>
    <div class="flex h-11 shrink-0 items-center gap-2 bg-panel-header px-2">
        <slot />
    </div>
</template>
