<script setup lang="ts">
/** A unified diff, line-numbered, additions and deletions tinted. */
import { computed } from "vue";
import { diffLines } from "@/lib/writing/diff";

const props = defineProps<{ diff: string }>();
const lines = computed(() => diffLines(props.diff).filter((l) => l.kind !== "meta"));

const TONE = {
    add: "bg-house-in/12",
    del: "bg-destructive/10",
    hunk: "bg-muted text-muted-foreground",
    ctx: "",
    meta: "text-muted-foreground",
} as const;
</script>

<template>
    <div class="overflow-x-auto rounded-md border border-border font-mono text-[11px] leading-snug">
        <div v-for="(l, i) in lines" :key="i" class="flex whitespace-pre" :class="TONE[l.kind]">
            <span class="w-9 shrink-0 pr-1 text-right text-muted-foreground/70 select-none tabular-nums">{{ l.oldNo ?? "" }}</span>
            <span class="w-9 shrink-0 pr-1 text-right text-muted-foreground/70 select-none tabular-nums">{{ l.newNo ?? "" }}</span>
            <span class="w-3 shrink-0 text-center select-none">{{ l.kind === "add" ? "+" : l.kind === "del" ? "−" : "" }}</span>
            <span class="pr-2">{{ l.text || " " }}</span>
        </div>
    </div>
</template>
