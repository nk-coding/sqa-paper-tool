<script setup lang="ts">
/**
 * The frame of a hover card over the manuscript PDF (a citation's paper, a comment): under its target,
 * above it where the window has no `room` (px) below. The pointer may move onto it.
 */
import { computed } from "vue";

defineOptions({ inheritAttrs: false });
const props = withDefaults(defineProps<{ box: DOMRect | null; room?: number }>(), { room: 160 });
const emit = defineEmits<{ enter: []; leave: [] }>();

const GAP = 4;
const WIDTH = 352; // max-w-88
const place = computed(() => {
    const b = props.box;
    if (!b) return { side: "bottom", style: {} };
    const below = b.bottom + props.room < window.innerHeight || b.top < window.innerHeight - b.bottom;
    const left = Math.max(8, Math.min(b.left, window.innerWidth - WIDTH - 8));
    return below
        ? { side: "bottom", style: { left: `${left}px`, top: `${b.bottom + GAP}px` } }
        : { side: "top", style: { left: `${left}px`, bottom: `${window.innerHeight - b.top + GAP}px` } };
});
</script>

<template>
    <Teleport to="body">
        <Transition name="motion-anchored">
            <div
                v-if="box"
                v-bind="$attrs"
                :data-side="place.side"
                class="motion-anchored fixed z-(--z-popover) flex max-w-88 flex-col gap-2 rounded-md border bg-popover p-2.5 text-xs text-popover-foreground shadow-md"
                :style="place.style"
                @pointerenter="emit('enter')"
                @pointerleave="emit('leave')"
            >
                <slot />
            </div>
        </Transition>
    </Teleport>
</template>
