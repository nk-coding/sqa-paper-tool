<script setup lang="ts">
/**
 * A paper's meta line ("Vaswani & Shazeer · 2017 · vaswani2017"): empty parts drop out, no stray separators.
 * A part with `href` is a link that opens in a new tab, `hint` its tooltip.
 */
import { TooltipHint } from "@/components/ui/tooltip";

interface Part { text: string | number | null | undefined; mono?: boolean; href?: string | null; hint?: string }
defineProps<{ parts: (Part | null | false)[] }>();
</script>

<template>
    <template v-for="(p, i) in parts.filter((x): x is Part => !!x && x.text !== '' && x.text != null)" :key="i">
        <template v-if="i"> · </template><TooltipHint v-if="p.href" :text="p.hint" side="bottom">
            <a :href="p.href" target="_blank" rel="noopener noreferrer" class="text-primary hover:underline" :class="p.mono && 'font-mono'" data-meta-link>{{ p.text }}</a>
        </TooltipHint>
        <span v-else :class="p.mono && 'font-mono'">{{ p.text }}</span>
    </template>
</template>
