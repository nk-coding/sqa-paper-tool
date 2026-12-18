<script setup lang="ts" generic="T extends string">
/**
 * A small segmented switch (layout Source | Both | PDF, Problems | Raw log, severity filters).
 * Never wraps. `size`: `bar` as tall as the other top-bar controls (h-7, roomier segments),
 * `row` for compact rows (h-7). An option may carry an icon and a count (a small inline badge);
 * `labelClass` lets a container query hide the labels of options that have an icon; `iconOnly` hides
 * them and names each option in a tooltip instead (a narrow top bar). On a phone it is always drawn
 * at the `row` size, a 28 px band of 24 px segments, whatever `size` says; each segment's tap target is
 * 44 px all the same (the `.phone` hit area, index.css), so it sits in a 44 px band (MobileBand).
 */
import { TooltipHint } from "@/components/ui/tooltip";
import type { SegmentedOption } from "./segmented";

defineProps<{ options: SegmentedOption<T>[]; label?: string; size?: "bar" | "row"; labelClass?: string; iconOnly?: boolean }>();
const model = defineModel<T>({ required: true });
</script>

<template>
    <div
        class="flex shrink-0 items-center rounded-md bg-tab-band p-0.5 text-xs whitespace-nowrap"
        :class="size ? 'h-7' : 'phone:h-7'"
        role="radiogroup"
        :aria-label="label"
    >
        <TooltipHint v-for="o in options" :key="o.value" :text="iconOnly && o.icon ? o.label : null" side="bottom">
            <button
                type="button"
                role="radio"
                :aria-checked="model === o.value"
                :aria-label="o.icon ? `${o.label}${o.count !== undefined ? ` ${o.count}` : ''}` : undefined"
                class="flex items-center gap-1 rounded transition-colors"
                :class="[
                    size === 'bar' ? 'h-full px-2.5 phone:px-3' : size === 'row' ? 'h-full px-2 phone:px-3' : 'px-2 py-0.5 phone:h-full phone:px-3',
                    model === o.value ? 'bg-tab-active font-medium text-foreground shadow-xs' : 'text-tab-fg-muted hover:text-foreground',
                ]"
                @click="model = o.value"
            >
                <component :is="o.icon" v-if="o.icon" class="size-3.5 shrink-0" :class="o.tint" aria-hidden="true" />
                <span :class="o.icon && (iconOnly ? 'sr-only' : labelClass)">{{ o.label }}</span>
                <span v-if="o.count !== undefined" class="rounded-full bg-foreground/10 px-1.5 text-[10px] leading-4 tabular-nums">{{ o.count }}</span>
            </button>
        </TooltipHint>
    </div>
</template>
