<script setup lang="ts">
import { computed } from "vue";
import { clipContext, textDiff } from "@/lib/text/diff";

/**
 * Word diff of a suggestion: struck-out old words, tinted new ones. Clamped (the default) it shows the
 * change with a little context, long unchanged stretches cut to "…", so the clamp never hides it;
 * `clamp` false shows the whole text. Long words and URLs wrap anywhere (`diff-text`).
 */
const props = withDefaults(defineProps<{ before: string; after: string; clamp?: boolean }>(), { clamp: true });
const ops = computed(() => {
    const d = textDiff(props.before, props.after);
    return props.clamp ? clipContext(d) : d;
});
</script>

<template>
    <p :class="clamp && 'line-clamp-6'" class="diff-text font-mono text-[11px] leading-relaxed" data-diff-preview>
        <template v-for="(o, i) in ops" :key="i">
            <del v-if="o.op === 'del'" class="bg-destructive/10 text-destructive">{{ o.text }}</del>
            <ins v-else-if="o.op === 'ins'" class="bg-house-in/15 text-house-in no-underline">{{ o.text }}</ins>
            <span v-else class="text-muted-foreground">{{ o.text }}</span>
        </template>
    </p>
</template>
