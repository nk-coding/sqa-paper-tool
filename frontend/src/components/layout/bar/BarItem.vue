<script setup lang="ts">
/**
 * One item of a fitting bar (`useFittingBar`): shown in full, in its compact form (`compact`: it has
 * one; the default slot gets `{ compact }`, so the content stays mounted and keeps its state), or —
 * when the bar is short of room — not at all, its `#menu` form then in the bar's "…" menu.
 * `priority`: higher stays longer (default 50). `hideable`: may leave the bar although it has no menu form (information only,
 * such as who else is here). `flex`: the item truncates down to this many px instead (a title).
 */
import { useSlots } from "vue";
import { useBarItem } from "./fittingBar";

const props = withDefaults(defineProps<{ priority?: number; compact?: boolean; hideable?: boolean; flex?: number }>(), { priority: 50, flex: undefined });
const slots = useSlots();
const state = useBarItem(
    () => ({ priority: props.priority, compact: props.compact, hideable: props.hideable || !!slots.menu }),
    () => slots.menu,
);
</script>

<template>
    <div
        v-if="state !== 'hidden'"
        class="flex items-center"
        :class="flex !== undefined ? 'min-w-0 shrink' : 'shrink-0'"
        :data-bar-min="flex"
        :data-bar-state="state"
        data-bar-item
    >
        <slot :compact="state === 'compact'" />
    </div>
</template>
