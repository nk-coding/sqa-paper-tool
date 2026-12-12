<script setup lang="ts">
import { computed } from "vue";
import { wordDiff } from "@/lib/annotations/diff";

/** Word diff of a suggestion: struck-out old words, tinted new ones (clamped unless `clamp` is false). */
const props = withDefaults(defineProps<{ before: string; after: string; clamp?: boolean }>(), { clamp: true });
const ops = computed(() => wordDiff(props.before, props.after));
</script>

<template>
    <p :class="clamp && 'line-clamp-6'" class="font-mono text-[11px] leading-relaxed whitespace-pre-wrap">
        <template v-for="(o, i) in ops" :key="i">
            <del v-if="o.op === 'del'" class="bg-destructive/10 text-destructive">{{ o.text }}</del>
            <ins v-else-if="o.op === 'ins'" class="bg-house-in/15 text-house-in no-underline">{{ o.text }}</ins>
            <span v-else class="text-muted-foreground">{{ o.text }}</span>
        </template>
    </p>
</template>
