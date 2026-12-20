<script setup lang="ts">
/**
 * A unified diff, line-numbered, additions and deletions tinted; in a replaced line the words that
 * changed are tinted stronger (`lineParts`). Lines wrap (`diff-text`) instead of scrolling sideways;
 * in a narrow box (the side panel, a phone; a container query on its own width) one number column (the
 * new line's, else the old one's) leaves the text its width. A hunk header spans the row.
 */
import { computed } from "vue";
import { diffLines, lineParts } from "@/lib/writing/diff";

const props = defineProps<{ diff: string }>();
const lines = computed(() => diffLines(props.diff).filter((l) => l.kind !== "meta"));
const parts = computed(() => lineParts(lines.value));

const TONE = {
    add: "bg-house-in/12",
    del: "bg-destructive/10",
    hunk: "bg-muted text-muted-foreground",
    ctx: "",
    meta: "text-muted-foreground",
} as const;
const WORD = { del: "rounded-xs bg-destructive/25", ins: "rounded-xs bg-house-in/30", same: "" } as const;
const NO = "shrink-0 pr-1 text-right text-muted-foreground/70 select-none tabular-nums";
</script>

<template>
    <div class="@container rounded-md border border-border font-mono text-[11px] leading-snug" data-diff-view>
        <div v-for="(l, i) in lines" :key="i" class="flex" :class="TONE[l.kind]">
            <span v-if="l.kind === 'hunk'" class="diff-text min-w-0 flex-1 px-2">{{ l.text }}</span>
            <template v-else>
                <span class="w-9 @max-sm:hidden" :class="NO">{{ l.oldNo ?? "" }}</span>
                <span class="w-9 @max-sm:hidden" :class="NO">{{ l.newNo ?? "" }}</span>
                <span class="hidden w-8 @max-sm:inline" :class="NO">{{ l.newNo ?? l.oldNo ?? "" }}</span>
                <span class="w-3 shrink-0 text-center select-none">{{ l.kind === "add" ? "+" : l.kind === "del" ? "−" : "" }}</span>
                <span class="diff-text min-w-0 flex-1 pr-2" data-diff-line-text>
                    <template v-if="parts[i]">
                        <span v-for="(p, k) in parts[i]" :key="k" :class="WORD[p.op]" :data-diff-word="p.op === 'same' ? undefined : p.op">{{ p.text }}</span>
                    </template>
                    <template v-else>{{ l.text || " " }}</template>
                </span>
            </template>
        </div>
    </div>
</template>
